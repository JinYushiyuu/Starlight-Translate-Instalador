"""Per-project theme audio configuration and playback."""
from __future__ import annotations

import logging
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from . import paths

logger = logging.getLogger(__name__)

class ThemeAudioController(QObject):
    playback_error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.output = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.output)
        self.player.positionChanged.connect(self._check_clip_duration)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.mediaStatusChanged.connect(self._handle_media_status)
        self.player.errorOccurred.connect(self._handle_error)

        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(40)
        self._fade_timer.timeout.connect(self._advance_fade)
        self._fade_started = 0.0
        self._fade_duration = 0.0
        self._fade_from = 0.0
        self._fade_to_volume = 0.0
        self._fade_done = None

        self._game_id = ""
        self._source = ""
        self._pending = None
        self._muted = False
        self._focused = True
        self._paused_for_focus = False
        self._clip_seconds = 0
        self._fade_in_seconds = 2
        self._fade_out_seconds = 2
        self._volume = 0.35
        self._continue_unfocused = False
        self._clip_fading = False

    @property
    def game_id(self) -> str:
        return self._game_id

    @property
    def is_playing(self) -> bool:
        return self.player.playbackState() == QMediaPlayer.PlayingState

    @property
    def has_active_source(self) -> bool:
        return bool(self._source) and self.player.playbackState() != QMediaPlayer.StoppedState

    @staticmethod
    def _resolve_source(value: str) -> QUrl | None:
        source = str(value or "").strip()
        if not source:
            return None

        url = QUrl(source)
        if url.isValid() and url.scheme().lower() in {"http", "https"}:
            return url if url.scheme().lower() == "https" and url.host() else None
        if url.isValid() and url.isLocalFile():
            return url if Path(url.toLocalFile()).is_file() else None

        path = Path(source).expanduser()
        if not path.is_absolute():
            path = paths.resource(source)
        if path.is_file():
            return QUrl.fromLocalFile(str(path.resolve()))
        return None

    def update_settings(self, settings: dict) -> None:
        self._volume = max(0, min(100, self._setting_int(settings, "theme_volume", 35))) / 100
        self._fade_in_seconds = max(0, min(10, self._setting_int(settings, "theme_fade_in_seconds", 2)))
        self._fade_out_seconds = max(0, min(10, self._setting_int(settings, "theme_fade_out_seconds", 2)))
        self._clip_seconds = max(0, min(300, self._setting_int(settings, "theme_duration_seconds", 0)))
        self._continue_unfocused = bool(settings.get("theme_play_when_unfocused", False))

        if not self._muted and self.has_active_source:
            self._fade_to(self._volume, 0.15)
        if self.is_playing:
            self._check_clip_duration()

    @staticmethod
    def _setting_int(settings: dict, key: str, default: int) -> int:
        try:
            return int(settings.get(key, default))
        except (TypeError, ValueError):
            return default

    def select_theme(self, game_id: str, source: str, muted: bool = False) -> None:
        url = self._resolve_source(source)
        if url is None:
            self.stop()
            self.playback_error.emit(f"Não foi possível localizar o tema configurado para {game_id}.")
            return

        same_source = game_id == self._game_id and source == self._source
        if same_source and self.player.playbackState() != QMediaPlayer.StoppedState:
            self.set_muted(muted)
            return

        self._pending = (game_id, source, url, muted)
        if self.is_playing:
            self._clip_fading = True
            self._fade_to(0.0, self._fade_out_seconds, self._start_pending)
        else:
            self._start_pending()

    def _start_pending(self) -> None:
        pending, self._pending = self._pending, None
        if pending is None:
            return
        game_id, source, url, muted = pending
        self.player.stop()
        self._game_id, self._source = game_id, source
        self._clip_fading = False
        self._muted = bool(muted)
        self._paused_for_focus = not self._focused and not self._continue_unfocused
        self.output.setMuted(self._muted)
        self.output.setVolume(0.0)
        self.player.setSource(url)
        self.player.play()

        if self._paused_for_focus:
            self._fade_to(0.0, self._fade_in_seconds, self.player.pause)
        else:
            self._fade_to(self._volume, self._fade_in_seconds)

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        self.output.setMuted(self._muted)
        if not self._muted and not self.has_active_source:
            self.select_theme(self._game_id, self._source, False)

    def set_window_focused(self, focused: bool) -> None:
        self._focused = bool(focused)
        if self._continue_unfocused:
            return
        if not self._focused and self.is_playing:
            self._paused_for_focus = True
            self._fade_to(0.0, self._fade_out_seconds, self._pause_for_focus)
        elif self._focused and self._paused_for_focus and self._source:
            self._paused_for_focus = False
            self.output.setVolume(0.0)
            self.player.play()
            self._fade_to(self._volume, self._fade_in_seconds)

    def _pause_for_focus(self) -> None:
        if not self._focused and self._paused_for_focus:
            self.player.pause()

    def _fade_to(self, target: float, duration: float, done=None) -> None:
        self._fade_timer.stop()
        self._fade_done = None
        self._fade_from = self.output.volume()
        self._fade_to_volume = max(0.0, min(1.0, target))
        self._fade_duration = max(0.0, duration)
        self._fade_started = time.monotonic()
        self._fade_done = done
        if self._fade_duration == 0:
            self.output.setVolume(self._fade_to_volume)
            callback, self._fade_done = self._fade_done, None
            if callback:
                callback()
            return
        self._fade_timer.start()

    def _advance_fade(self) -> None:
        fraction = min(1.0, (time.monotonic() - self._fade_started) / self._fade_duration)
        volume = self._fade_from + (self._fade_to_volume - self._fade_from) * fraction
        self.output.setVolume(volume)
        if fraction >= 1.0:
            self._fade_timer.stop()
            callback, self._fade_done = self._fade_done, None
            if callback:
                callback()

    def _check_clip_duration(self, position: int | None = None) -> None:
        if self._clip_fading:
            return
        duration_ms = self._clip_seconds * 1000
        track_duration_ms = self.player.duration()
        if track_duration_ms > 0:
            duration_ms = min(duration_ms, track_duration_ms) if duration_ms else track_duration_ms
        if duration_ms <= 0:
            return
        fade_ms = min(self._fade_out_seconds * 1000, duration_ms)
        fade_start = max(0, duration_ms - fade_ms)
        current_position = self.player.position() if position is None else position
        if current_position >= fade_start:
            self._clip_fading = True
            self._fade_to(0.0, fade_ms / 1000, self._stop_after_clip)

    def _on_duration_changed(self, _duration: int) -> None:
        self._check_clip_duration()

    def _stop_after_clip(self) -> None:
        self.player.stop()
        self.output.setVolume(0.0)

    def _handle_media_status(self, status) -> None:
        if status == QMediaPlayer.EndOfMedia:
            self._clip_fading = True
            self.output.setVolume(0.0)

    def _handle_error(self, _error, message: str) -> None:
        text = str(message or "Erro de reprodução de áudio.")
        logger.warning("Não foi possível reproduzir o tema do projeto %s: %s", self._game_id, text)
        self.playback_error.emit(text)

    def stop(self) -> None:
        self._fade_timer.stop()
        self._fade_done = None
        self._pending = None
        self._clip_fading = False
        self._paused_for_focus = False
        self.player.stop()
        self.output.setVolume(0.0)
        self._game_id = ""
        self._source = ""
