"""
Engine Service
==============

Wraps a single, persistent python-chess UCI engine process (Stockfish).
The engine is started lazily on first use and reused for the lifetime of the
application process, which avoids the overhead of spawning a new engine for
every analysis request.

This module exposes a module-level singleton, ``engine_service``, which the
rest of the application imports and calls into.
"""

from __future__ import annotations

import collections
import copy
import logging
import threading
from dataclasses import dataclass, field

import chess
import chess.engine

logger = logging.getLogger("chess_engine")


@dataclass
class EngineLine:
    """A single principal variation returned by the engine."""

    multipv_rank: int
    eval_cp: int | None
    eval_mate: int | None
    best_move_uci: str | None
    best_move_san: str | None
    pv_uci: list[str] = field(default_factory=list)
    pv_san: list[str] = field(default_factory=list)
    depth: int = 0
    nodes: int = 0
    nps: int = 0
    thinking_time_ms: int = 0

    def to_dict(self) -> dict:
        return {
            "multipv_rank": self.multipv_rank,
            "eval_cp": self.eval_cp,
            "eval_mate": self.eval_mate,
            "best_move_uci": self.best_move_uci,
            "best_move_san": self.best_move_san,
            "pv_uci": self.pv_uci,
            "pv_san": self.pv_san,
            "depth": self.depth,
            "nodes": self.nodes,
            "nps": self.nps,
            "thinking_time_ms": self.thinking_time_ms,
        }


class EngineUnavailableError(RuntimeError):
    """Raised when the Stockfish process cannot be started or has died."""


class EngineService:
    """Thread-safe wrapper around a single persistent Stockfish process."""

    def __init__(self, cache_maxsize: int = 2000):
        self._engine: chess.engine.SimpleEngine | None = None
        self._lock = threading.Lock()
        self._path: str = "stockfish"
        self._configured_options: dict = {}
        self._default_depth: int = 16
        self._default_multipv: int = 3
        self._default_movetime_ms: int = 800
        self._analysis_depth: int = 16
        self._analysis_multipv: int = 3
        self._analysis_timeout_ms: int = 30000
        self._analysis_debug: bool = False

        # Thread-safe bounded in-memory LRU position cache
        self._cache: collections.OrderedDict[tuple, list[EngineLine]] = collections.OrderedDict()
        self._cache_lock = threading.Lock()
        self._cache_maxsize: int = cache_maxsize
        self._cache_hits: int = 0
        self._cache_misses: int = 0
        self._evaluations_count: int = 0

    def init_app(self, app) -> None:
        """Bind configuration from the Flask app. Engine starts lazily."""
        self._path = app.config["STOCKFISH_PATH"]
        self._configured_options = {
            "Threads": app.config["STOCKFISH_THREADS"],
            "Hash": app.config["STOCKFISH_HASH_MB"],
        }
        self._default_depth = app.config["STOCKFISH_DEPTH"]
        self._default_multipv = app.config["STOCKFISH_MULTIPV"]
        self._default_movetime_ms = app.config["STOCKFISH_MOVETIME_MS"]
        self._analysis_depth = app.config.get("ANALYSIS_DEPTH", self._default_depth)
        self._analysis_multipv = app.config.get("ANALYSIS_MULTIPV", self._default_multipv)
        self._analysis_timeout_ms = app.config.get("ANALYSIS_TIMEOUT_MS", 30000)
        self._analysis_debug = bool(app.config.get("ANALYSIS_DEBUG", False))
        self._cache_maxsize = app.config.get("STOCKFISH_CACHE_MAXSIZE", self._cache_maxsize)

    @property
    def analysis_depth(self) -> int:
        return self._analysis_depth

    @property
    def analysis_multipv(self) -> int:
        return self._analysis_multipv

    def _ensure_started(self) -> chess.engine.SimpleEngine:
        if self._engine is not None:
            return self._engine
        try:
            logger.info("Starting Stockfish engine process at '%s'", self._path)
            engine = chess.engine.SimpleEngine.popen_uci(self._path)
            if self._configured_options:
                engine.configure(self._configured_options)
            self._engine = engine
            logger.info("Stockfish engine started successfully")
            return engine
        except (FileNotFoundError, chess.engine.EngineTerminatedError, OSError) as exc:
            logger.error("Failed to start Stockfish engine: %s", exc)
            raise EngineUnavailableError(
                f"Could not start Stockfish at '{self._path}'. "
                "Please verify STOCKFISH_PATH in your environment configuration."
            ) from exc

    def shutdown(self) -> None:
        with self._lock:
            if self._engine is not None:
                try:
                    self._engine.quit()
                    logger.info("Stockfish engine process terminated cleanly")
                except Exception as exc:  # noqa: BLE001 - best effort on shutdown
                    logger.warning("Error shutting down engine: %s", exc)
                finally:
                    self._engine = None

    def _restart(self) -> chess.engine.SimpleEngine:
        self.shutdown()
        return self._ensure_started()

    def analyze_fen(
        self,
        fen: str,
        depth: int | None = None,
        multipv: int | None = None,
        movetime_ms: int | None = None,
        review_mode: bool = True,
        game: object | None = None,
    ) -> list[EngineLine]:
        """
        Analyze a FEN position and return up to ``multipv`` engine lines,
        ordered best-first from White's perspective.
        """
        try:
            board = chess.Board(fen)
        except ValueError as exc:
            raise ValueError(f"Invalid FEN: {fen}") from exc
        return self.analyze_board(
            board,
            depth=depth,
            multipv=multipv,
            movetime_ms=movetime_ms,
            review_mode=review_mode,
            game=game,
        )

    def analyze_board(
        self,
        board: chess.Board,
        depth: int | None = None,
        multipv: int | None = None,
        movetime_ms: int | None = None,
        review_mode: bool = True,
        game: object | None = None,
    ) -> list[EngineLine]:
        """
        Analyze a python-chess Board (preserving move_stack for repetition / 50-move
        awareness) and return up to ``multipv`` engine lines from White's perspective.
        """
        if review_mode:
            depth = depth or self._analysis_depth
            multipv = multipv or self._analysis_multipv
            timeout_ms = movetime_ms or self._analysis_timeout_ms
        else:
            depth = depth or self._default_depth
            multipv = multipv or self._default_multipv
            timeout_ms = movetime_ms or self._default_movetime_ms

        # Include repetition / halfmove history context in the cache key so isolated FENs
        # and history-backed boards with repetition threats do not collide.
        history_tail = tuple(m.uci() for m in board.move_stack[-8:])
        cache_key = (
            board.fen(),
            history_tail,
            board.is_repetition(2),
            depth,
            multipv,
            timeout_ms,
        )
        with self._cache_lock:
            if cache_key in self._cache:
                self._cache.move_to_end(cache_key)
                self._cache_hits += 1
                return [copy.deepcopy(line) for line in self._cache[cache_key]]
            self._cache_misses += 1

        # Terminal game states (checkmate / stalemate) have no legal moves;
        # engine analysis would block or fail. Handle them deterministically.
        if board.is_checkmate():
            terminal_line = EngineLine(
                multipv_rank=1,
                eval_cp=None,
                eval_mate=0,
                best_move_uci=None,
                best_move_san=None,
                depth=depth,
            )
            with self._cache_lock:
                self._evaluations_count += 1
                self._cache[cache_key] = [copy.deepcopy(terminal_line)]
                self._cache.move_to_end(cache_key)
                if len(self._cache) > self._cache_maxsize:
                    self._cache.popitem(last=False)
            return [terminal_line]

        if board.is_stalemate() or board.is_insufficient_material():
            terminal_line = EngineLine(
                multipv_rank=1,
                eval_cp=0,
                eval_mate=None,
                best_move_uci=None,
                best_move_san=None,
                depth=depth,
            )
            with self._cache_lock:
                self._evaluations_count += 1
                self._cache[cache_key] = [copy.deepcopy(terminal_line)]
                self._cache.move_to_end(cache_key)
                if len(self._cache) > self._cache_maxsize:
                    self._cache.popitem(last=False)
            return [terminal_line]

        limit = chess.engine.Limit(depth=depth, time=timeout_ms / 1000.0)

        with self._lock:
            try:
                engine = self._ensure_started()
                infos = engine.analyse(board, limit, multipv=multipv, game=game)
            except (chess.engine.EngineTerminatedError, BrokenPipeError):
                logger.warning("Engine process died mid-analysis; restarting")
                engine = self._restart()
                infos = engine.analyse(board, limit, multipv=multipv, game=game)

        if isinstance(infos, dict):
            infos = [infos]

        lines: list[EngineLine] = []
        for rank, info in enumerate(infos, start=1):
            lines.append(self._info_to_line(board, info, rank))

        if lines:
            top = lines[0]
            logger.info(
                "Engine analysis: depth=%d/%d multipv=%d nodes=%d time_ms=%d fen=%s",
                top.depth,
                depth,
                multipv,
                top.nodes,
                top.thinking_time_ms,
                board.fen(),
            )
            if self._analysis_debug:
                print(
                    f"[ANALYSIS_DEBUG] depth={top.depth}/{depth} multipv={multipv} "
                    f"nodes={top.nodes} time_ms={top.thinking_time_ms} fen={board.fen()}"
                )
            if top.depth < depth and top.thinking_time_ms >= int(timeout_ms * 0.90) and top.eval_mate is None:
                logger.warning(
                    "Engine safety timeout triggered (%dms/%dms) before reaching target depth %d (reached %d) on %s",
                    top.thinking_time_ms,
                    timeout_ms,
                    depth,
                    top.depth,
                    board.fen(),
                )

        # Store in LRU cache with eviction if exceeding maxsize
        with self._cache_lock:
            self._evaluations_count += 1
            self._cache[cache_key] = [copy.deepcopy(line) for line in lines]
            self._cache.move_to_end(cache_key)
            if len(self._cache) > self._cache_maxsize:
                self._cache.popitem(last=False)

        return lines

    def get_cache_stats(self) -> dict:
        """Return cache hit, miss, count, and size metrics."""
        with self._cache_lock:
            return {
                "size": len(self._cache),
                "maxsize": self._cache_maxsize,
                "hits": self._cache_hits,
                "misses": self._cache_misses,
                "evaluations_count": self._evaluations_count,
            }

    def clear_cache(self) -> None:
        """Clear all cached position evaluations and reset metrics."""
        with self._cache_lock:
            self._cache.clear()
            self._cache_hits = 0
            self._cache_misses = 0
            self._evaluations_count = 0

    def best_move(self, fen: str, movetime_ms: int | None = None) -> dict | None:
        """Quick-play helper: return only the single best move (not used for saved game reviews)."""
        lines = self.analyze_fen(fen, multipv=1, movetime_ms=movetime_ms, review_mode=False)
        return lines[0].to_dict() if lines else None

    @staticmethod
    def _info_to_line(board: chess.Board, info: dict, rank: int) -> EngineLine:
        score = info.get("score")
        eval_cp = None
        eval_mate = None
        if score is not None:
            pov = score.white()  # normalize to White's point of view
            if pov.is_mate():
                eval_mate = pov.mate()
            else:
                eval_cp = pov.score()

        pv = info.get("pv", [])
        pv_uci = [m.uci() for m in pv]

        pv_san = []
        best_move_san = None
        best_move_uci = None
        if pv:
            replay_board = board.copy()
            for move in pv:
                try:
                    san = replay_board.san(move)
                except (ValueError, AssertionError):
                    break
                pv_san.append(san)
                replay_board.push(move)
            best_move_uci = pv[0].uci()
            best_move_san = pv_san[0] if pv_san else None

        return EngineLine(
            multipv_rank=rank,
            eval_cp=eval_cp,
            eval_mate=eval_mate,
            best_move_uci=best_move_uci,
            best_move_san=best_move_san,
            pv_uci=pv_uci,
            pv_san=pv_san,
            depth=info.get("depth", 0),
            nodes=info.get("nodes", 0),
            nps=info.get("nps", 0),
            thinking_time_ms=int(info.get("time", 0) * 1000),
        )

    @property
    def is_running(self) -> bool:
        return self._engine is not None


# Module-level singleton used throughout the application.
engine_service = EngineService()
