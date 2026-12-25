from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime
import io
import json
import os
from pathlib import Path
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox
from typing import Callable
import urllib.request
import zipfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageGrab, ImageOps, ImageTk

# =============================================================================
# Constantes & Paleta (tema escuro estilo Discord)
# =============================================================================

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".gif",
    ".tif",
    ".tiff",
    ".jfif",
}

VIDEO_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".webm",
    ".mkv",
    ".avi",
    ".m4v",
    ".wmv",
}

SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

FILE_DIALOG_TYPES = [
    (
        "Imagens e vídeos suportados",
        "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff *.jfif *.mp4 *.mov *.webm *.mkv *.avi *.m4v *.wmv",
    ),
    (
        "Apenas imagens",
        "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff *.jfif",
    ),
    (
        "Apenas vídeos",
        "*.mp4 *.mov *.webm *.mkv *.avi *.m4v *.wmv",
    ),
    ("Todos os arquivos", "*.*"),
]


def is_video_path(path: Path | str) -> bool:
    """Retorna True se o caminho tiver extensão de vídeo suportada."""
    return Path(path).suffix.lower() in VIDEO_EXTENSIONS


def format_media_duration(seconds: float | None) -> str:
    """Formata duração em segundos como M:SS (ex.: 0:12, 1:05)."""
    if seconds is None or seconds < 0:
        return ""
    total_sec = max(0, int(round(seconds)))
    mins, secs = divmod(total_sec, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"

# Paleta do vídeo (capa +18)
COVER_BG_HEX = "#121316"
COVER_BG_RGB = (18, 19, 22)
COVER_PANEL_HEX = "#18191d"
COVER_CARD_HEX = "#1e1f22"
COVER_BORDER_HEX = "#2e3035"
COVER_ACCENT_HEX = "#da373c"
COVER_ACCENT_RING_HEX = "#5c1f23"
COVER_TEXT_HEX = "#f2f3f5"
COVER_MUTED_HEX = "#b5bac1"

# Paleta da interface (Tkinter)
UI_BG = "#1e1f22"
UI_SURFACE = "#2b2d31"
UI_INPUT = "#18191c"
UI_DROP_BG = "#23252a"
UI_DROP_BORDER = "#4e5058"
UI_BORDER = "#3a3d45"
UI_TEXT = "#f2f3f5"
UI_MUTED = "#b5bac1"
UI_PRIMARY = "#5865f2"
UI_PRIMARY_HOVER = "#4752c4"
UI_DANGER = "#da373c"
UI_SUCCESS = "#23a55a"
UI_BTN = "#383a40"
UI_BTN_HOVER = "#454850"

@dataclass(frozen=True)
class CoverMode:
    key: str
    button_label: str
    badge_text: str
    default_title: str
    info_label: str
    accent_hex: str
    ring_hex: str
    badge_fg_hex: str
    file_suffix: str


COVER_MODES: dict[str, CoverMode] = {
    "18+": CoverMode(
        key="18+",
        button_label="+18",
        badge_text="+18",
        default_title="CONTEÚDO +18",
        info_label="INFO DO CONTEÚDO",
        accent_hex="#da373c",
        ring_hex="#5c1f23",
        badge_fg_hex="#f2f3f5",
        file_suffix="_18plus",
    ),
    "16+": CoverMode(
        key="16+",
        button_label="+16",
        badge_text="+16",
        default_title="CONTEÚDO +16",
        info_label="INFO DO CONTEÚDO",
        accent_hex="#ed7d2b",
        ring_hex="#5c3114",
        badge_fg_hex="#f2f3f5",
        file_suffix="_16plus",
    ),
    "14+": CoverMode(
        key="14+",
        button_label="+14",
        badge_text="+14",
        default_title="CONTEÚDO +14",
        info_label="INFO DO CONTEÚDO",
        accent_hex="#f0b232",
        ring_hex="#594314",
        badge_fg_hex="#141518",
        file_suffix="_14plus",
    ),
    "sensivel": CoverMode(
        key="sensivel",
        button_label="Sensível",
        badge_text="!!",
        default_title="CONTEÚDO SENSÍVEL",
        info_label="AVISO DE CONTEÚDO",
        accent_hex="#c83e74",
        ring_hex="#521b31",
        badge_fg_hex="#f2f3f5",
        file_suffix="_sensivel",
    ),
    "spoiler": CoverMode(
        key="spoiler",
        button_label="Spoiler",
        badge_text="!",
        default_title="AVISO DE SPOILER",
        info_label="INFO DO SPOILER",
        accent_hex="#5865f2",
        ring_hex="#282e68",
        badge_fg_hex="#f2f3f5",
        file_suffix="_spoiler",
    ),
}


def get_cover_mode(mode_key: str) -> CoverMode:
    """Retorna o modo de capa correspondente, com fallback seguro para +18."""
    return COVER_MODES.get(mode_key, COVER_MODES["18+"])


DEFAULT_MODE = "18+"
DEFAULT_TITLE = COVER_MODES[DEFAULT_MODE].default_title
DEFAULT_SUBTITLE = "Clique para reproduzir e visualizar"
DEFAULT_INFO_LABEL = COVER_MODES[DEFAULT_MODE].info_label
DEFAULT_COVER_DURATION = 0.5
DEFAULT_IMAGE_DURATION = 3.0
DEFAULT_FPS = 30
DEFAULT_MANUAL_COMMENT_FONT_SIZE = 48
DEFAULT_BLUR_BG = True
DEFAULT_BOTTOM_BAR = True
DEFAULT_BOTTOM_BAR_COLOR = "#0e0f12"
DEFAULT_BOTTOM_BAR_TEXT = ""
BOTTOM_BAR_RGB = (14, 15, 18)

BOTTOM_BAR_TEXT_PRESETS: list[tuple[str, str]] = [
    ("(Sem texto)", ""),
    ("Pause o vídeo para ver com calma", "Pause o vídeo para ver com calma"),
    ("Espaço reservado p/ controles do player", "Espaço reservado para os controles do player"),
    ("Aviso: conteúdo restrito", "Aviso: conteúdo restrito"),
    ("Não compartilhe fora do servidor", "Não compartilhe fora do servidor"),
]

BOTTOM_BAR_COLOR_PRESETS: list[tuple[str, str]] = [
    ("Escuro padrão (#0e0f12)", "#0e0f12"),
    ("Preto puro (#000000)", "#000000"),
    ("Cinza Discord (#1e1f22)", "#1e1f22"),
    ("Azul Discord (#5865f2)", "#5865f2"),
    ("Vermelho +18 (#da373c)", "#da373c"),
]


def parse_hex_color(
    hex_str: str,
    fallback: str = DEFAULT_BOTTOM_BAR_COLOR,
) -> tuple[str, tuple[int, int, int]]:
    """Valida cor hexadecimal #RRGGBB e retorna (hex_normalizado, (r, g, b))."""
    candidate = (hex_str or "").strip()
    if len(candidate) == 7 and candidate.startswith("#"):
        try:
            r = int(candidate[1:3], 16)
            g = int(candidate[3:5], 16)
            b = int(candidate[5:7], 16)
            return candidate.lower(), (r, g, b)
        except ValueError:
            pass
    fb = fallback.strip()
    if len(fb) == 7 and fb.startswith("#"):
        return fb.lower(), (int(fb[1:3], 16), int(fb[3:5], 16), int(fb[5:7], 16))
    return DEFAULT_BOTTOM_BAR_COLOR, BOTTOM_BAR_RGB


def contrasting_text_hex(rgb: tuple[int, int, int], muted: bool = False) -> str:
    """Escolhe texto claro ou escuro automaticamente conforme a luminância da cor de fundo."""
    luminance = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    if luminance >= 150:
        return "#26282e" if muted else "#141518"
    return "#c4c9d0" if muted else "#f2f3f5"


CONFIG_PATH = Path(__file__).resolve().parent / "config.json"
APP_ICON_ICO = Path(__file__).resolve().parent / "assets" / "icon.ico"
APP_ICON_PNG = Path(__file__).resolve().parent / "assets" / "icon.png"
MAX_COMMENT_HISTORY_PER_MODE = 30
DEFAULT_AUTO_CLEANUP = True
DEFAULT_CLEANUP_MAX_DAYS = 1
DEFAULT_CLEANUP_MAX_FILES = 5
DEFAULT_MINIMIZE_TO_TRAY = True
DEFAULT_GLOBAL_HOTKEY_ENABLED = True
DEFAULT_GLOBAL_HOTKEY = "Ctrl+Shift+V"
DEFAULT_AUTO_CLEAR_ON_COPY = False
APP_OUTPUT_DIR = Path(__file__).resolve().parent / "output"
GENERATED_SUFFIXES = tuple(m.file_suffix for m in COVER_MODES.values()) + ("_censored",)
LOCAL_FFMPEG_PATH = (
    Path(__file__).resolve().parent / "bin" / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
)
FFMPEG_DOWNLOAD_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def _norm_path_key(path: Path | str) -> str:
    return os.path.normcase(str(Path(path).resolve()))


def is_generated_output_name(path: Path) -> bool:
    """Retorna True se o nome do .mp4 corresponder aos sufixos gerados pelo app."""
    return path.suffix.lower() == ".mp4" and path.stem.lower().endswith(GENERATED_SUFFIXES)


def normalize_generated_files(raw: object) -> list[dict]:
    """Sanitiza a lista de vídeos gerados pelo app (deduplicada e ordenada do mais novo)."""
    if not isinstance(raw, list):
        return []
    by_key: dict[str, dict] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        raw_path = entry.get("path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            continue
        try:
            resolved = str(Path(raw_path).resolve())
        except OSError:
            resolved = raw_path.strip()
        try:
            created_at = float(entry.get("created_at", 0.0))
        except (TypeError, ValueError):
            created_at = 0.0
        key = os.path.normcase(resolved)
        prev = by_key.get(key)
        if prev is None or created_at > prev["created_at"]:
            by_key[key] = {"path": resolved, "created_at": created_at}
    return sorted(by_key.values(), key=lambda e: e["created_at"], reverse=True)


def record_generated_files(
    ledger: list[dict],
    paths: list[Path],
    now: float | None = None,
) -> list[dict]:
    """Registra/atualiza os caminhos recém-gerados pelo app com timestamp atual."""
    ts = time.time() if now is None else float(now)
    combined = list(ledger)
    for p in paths:
        try:
            resolved = str(Path(p).resolve())
        except OSError:
            resolved = str(p)
        combined.append({"path": resolved, "created_at": ts})
    return normalize_generated_files(combined)


def discover_legacy_output_files(
    ledger: list[dict],
    output_dir: Path = APP_OUTPUT_DIR,
) -> list[dict]:
    """Descobre apenas .mp4 gerados anteriormente dentro da pasta dedicada ./output."""
    if not output_dir.is_dir():
        return normalize_generated_files(ledger)
    known = {os.path.normcase(e["path"]) for e in ledger}
    combined = list(ledger)
    try:
        for child in output_dir.iterdir():
            if not child.is_file() or not is_generated_output_name(child):
                continue
            resolved = str(child.resolve())
            key = os.path.normcase(resolved)
            if key in known:
                continue
            try:
                mtime = float(child.stat().st_mtime)
            except OSError:
                continue
            known.add(key)
            combined.append({"path": resolved, "created_at": mtime})
    except OSError:
        pass
    return normalize_generated_files(combined)


def cleanup_generated_files(
    ledger: list[dict],
    max_age_days: float = DEFAULT_CLEANUP_MAX_DAYS,
    max_files: int = DEFAULT_CLEANUP_MAX_FILES,
    protect_paths: set[Path] | None = None,
    now: float | None = None,
) -> tuple[list[dict], list[Path]]:
    """Remove somente .mp4 rastreados que excedam idade (dias) e/ou limite de quantidade."""
    now_ts = time.time() if now is None else float(now)
    max_age_sec = max(0.0, float(max_age_days)) * 86400.0
    limit_files = max(0, int(max_files))
    protect_keys = {_norm_path_key(p) for p in (protect_paths or set())}

    existing: list[tuple[dict, Path, str, float]] = []
    for entry in normalize_generated_files(ledger):
        p = Path(entry["path"])
        if not p.is_file() or p.suffix.lower() != ".mp4":
            continue
        try:
            mtime = float(p.stat().st_mtime)
        except OSError:
            continue
        eff_ts = max(float(entry["created_at"]), mtime)
        existing.append(({"path": str(p.resolve()), "created_at": eff_ts}, p, _norm_path_key(p), eff_ts))

    to_delete: dict[str, tuple[dict, Path]] = {}
    survivors: list[tuple[dict, Path, str, float]] = []

    # Regra 1: idade máxima (dias)
    for item in existing:
        entry, p, key, eff_ts = item
        if max_age_sec > 0.0 and key not in protect_keys and (now_ts - eff_ts) > max_age_sec:
            to_delete[key] = (entry, p)
        else:
            survivors.append(item)

    # Regra 2: quantidade máxima de arquivos (mantém os mais novos)
    survivors.sort(key=lambda item: item[3], reverse=True)
    kept: list[dict] = []
    if limit_files > 0:
        for idx, (entry, p, key, _eff_ts) in enumerate(survivors):
            if idx >= limit_files and key not in protect_keys:
                to_delete[key] = (entry, p)
            else:
                kept.append(entry)
    else:
        kept = [entry for entry, _p, _k, _ts in survivors]

    deleted: list[Path] = []
    for entry, p in to_delete.values():
        try:
            p.unlink()
            deleted.append(p)
        except OSError:
            # Mantém no registro para tentar novamente se o arquivo estiver em uso
            kept.append(entry)

    return normalize_generated_files(kept), deleted


def default_comment_history() -> dict[str, list[str]]:
    """Retorna um dicionário vazio de frases salvas separado por modo."""
    return {key: [] for key in COVER_MODES}


def normalize_comment_history(raw: object) -> dict[str, list[str]]:
    """Sanitiza histórico de frases por modo (sem vazios, sem duplicatas, limite fixo)."""
    result = default_comment_history()
    if not isinstance(raw, dict):
        return result

    for mode_key in COVER_MODES:
        entries = raw.get(mode_key)
        if not isinstance(entries, list):
            continue
        seen: set[str] = set()
        cleaned: list[str] = []
        for entry in entries:
            if not isinstance(entry, str):
                continue
            phrase = entry.strip()
            if not phrase:
                continue
            fold = phrase.casefold()
            if fold in seen:
                continue
            seen.add(fold)
            cleaned.append(phrase)
            if len(cleaned) >= MAX_COMMENT_HISTORY_PER_MODE:
                break
        result[mode_key] = cleaned
    return result


def record_comment_phrase(
    history: dict[str, list[str]],
    mode_key: str,
    phrase: str,
) -> bool:
    """Adiciona ou move uma frase para o topo do histórico do modo informado."""
    clean = (phrase or "").strip()
    if not clean:
        return False
    key = get_cover_mode(mode_key).key
    bucket = history.setdefault(key, [])
    fold = clean.casefold()
    new_bucket = [clean]
    for item in bucket:
        if item.strip().casefold() != fold:
            new_bucket.append(item)
        if len(new_bucket) >= MAX_COMMENT_HISTORY_PER_MODE:
            break
    history[key] = new_bucket
    return True


def delete_comment_phrase(
    history: dict[str, list[str]],
    mode_key: str,
    phrase: str,
) -> bool:
    """Remove uma frase específica do histórico do modo informado."""
    key = get_cover_mode(mode_key).key
    bucket = history.get(key)
    if not bucket:
        return False
    fold = (phrase or "").strip().casefold()
    remaining = [item for item in bucket if item.strip().casefold() != fold]
    if len(remaining) == len(bucket):
        return False
    history[key] = remaining
    return True


def filter_comment_phrases(
    history: dict[str, list[str]],
    mode_key: str,
    query: str,
    exclude_exact: bool = False,
) -> list[str]:
    """Filtra frases do modo priorizando prefixo e depois trecho contido."""
    key = get_cover_mode(mode_key).key
    bucket = history.get(key, [])
    q = (query or "").strip().casefold()
    if not q:
        return list(bucket)

    prefix_matches: list[str] = []
    sub_matches: list[str] = []
    for item in bucket:
        item_fold = item.strip().casefold()
        if exclude_exact and item_fold == q:
            continue
        if item_fold.startswith(q):
            prefix_matches.append(item)
        elif q in item_fold:
            sub_matches.append(item)
    return prefix_matches + sub_matches


def default_config() -> dict:
    """Retorna as configurações padrão do aplicativo."""
    return {
        "mode": DEFAULT_MODE,
        "title": DEFAULT_TITLE,
        "comment_font_auto": True,
        "comment_font_size": str(DEFAULT_MANUAL_COMMENT_FONT_SIZE),
        "cover_duration": str(DEFAULT_COVER_DURATION),
        "image_duration": str(DEFAULT_IMAGE_DURATION),
        "blur_bg": DEFAULT_BLUR_BG,
        "bottom_bar": DEFAULT_BOTTOM_BAR,
        "bottom_bar_color": DEFAULT_BOTTOM_BAR_COLOR,
        "bottom_bar_text": DEFAULT_BOTTOM_BAR_TEXT,
        "comment_history": default_comment_history(),
        "auto_cleanup": DEFAULT_AUTO_CLEANUP,
        "cleanup_max_days": str(DEFAULT_CLEANUP_MAX_DAYS),
        "cleanup_max_files": str(DEFAULT_CLEANUP_MAX_FILES),
        "generated_files": [],
        "same_folder": True,
        "output_dir": str((Path.cwd() / "output").resolve()),
        "minimize_to_tray": DEFAULT_MINIMIZE_TO_TRAY,
        "global_hotkey_enabled": DEFAULT_GLOBAL_HOTKEY_ENABLED,
        "global_hotkey": DEFAULT_GLOBAL_HOTKEY,
        "auto_clear_on_copy": DEFAULT_AUTO_CLEAR_ON_COPY,
    }


def load_config(path: Path = CONFIG_PATH) -> dict:
    """Carrega configurações salvas do JSON, mesclando com os padrões."""
    cfg = default_config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return cfg
    except (OSError, ValueError, TypeError):
        return cfg

    if isinstance(raw.get("mode"), str):
        cfg["mode"] = get_cover_mode(raw["mode"]).key
    if isinstance(raw.get("title"), str):
        cfg["title"] = raw["title"]
    if isinstance(raw.get("comment_font_auto"), bool):
        cfg["comment_font_auto"] = raw["comment_font_auto"]
    if raw.get("comment_font_size") is not None:
        cfg["comment_font_size"] = str(raw["comment_font_size"])
    if raw.get("cover_duration") is not None:
        cfg["cover_duration"] = str(raw["cover_duration"])
    if raw.get("image_duration") is not None:
        cfg["image_duration"] = str(raw["image_duration"])
    if isinstance(raw.get("blur_bg"), bool):
        cfg["blur_bg"] = raw["blur_bg"]
    if isinstance(raw.get("bottom_bar"), bool):
        cfg["bottom_bar"] = raw["bottom_bar"]
    if isinstance(raw.get("bottom_bar_color"), str):
        cfg["bottom_bar_color"], _ = parse_hex_color(raw["bottom_bar_color"])
    if isinstance(raw.get("bottom_bar_text"), str):
        cfg["bottom_bar_text"] = raw["bottom_bar_text"]
    if "comment_history" in raw:
        cfg["comment_history"] = normalize_comment_history(raw.get("comment_history"))
    if isinstance(raw.get("auto_cleanup"), bool):
        cfg["auto_cleanup"] = raw["auto_cleanup"]
    if raw.get("cleanup_max_days") is not None:
        cfg["cleanup_max_days"] = str(raw["cleanup_max_days"])
    if raw.get("cleanup_max_files") is not None:
        cfg["cleanup_max_files"] = str(raw["cleanup_max_files"])
    if "generated_files" in raw:
        cfg["generated_files"] = normalize_generated_files(raw.get("generated_files"))
    if isinstance(raw.get("same_folder"), bool):
        cfg["same_folder"] = raw["same_folder"]
    if isinstance(raw.get("output_dir"), str) and raw["output_dir"].strip():
        cfg["output_dir"] = raw["output_dir"].strip()
    if isinstance(raw.get("minimize_to_tray"), bool):
        cfg["minimize_to_tray"] = raw["minimize_to_tray"]
    if isinstance(raw.get("global_hotkey_enabled"), bool):
        cfg["global_hotkey_enabled"] = raw["global_hotkey_enabled"]
    if isinstance(raw.get("global_hotkey"), str):
        parsed_hk = parse_hotkey_string(raw["global_hotkey"])
        cfg["global_hotkey"] = parsed_hk[2] if parsed_hk is not None else DEFAULT_GLOBAL_HOTKEY
    if isinstance(raw.get("auto_clear_on_copy"), bool):
        cfg["auto_clear_on_copy"] = raw["auto_clear_on_copy"]

    return cfg


def save_config(data: dict, path: Path = CONFIG_PATH) -> None:
    """Salva configurações de forma atômica em UTF-8."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(str(tmp_path), str(path))
    except OSError:
        pass

# =============================================================================
# 1. Motor de Imagem & Renderização do Frame de Capa (Pillow puro)
# =============================================================================


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Carrega fonte Windows com bom suporte a acentos em português."""
    size = max(8, int(size))
    fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    candidates = (
        [
            fonts_dir / "segoeuib.ttf",
            fonts_dir / "arialbd.ttf",
            Path("segoeuib.ttf"),
            Path("arialbd.ttf"),
        ]
        if bold
        else [
            fonts_dir / "segoeui.ttf",
            fonts_dir / "arial.ttf",
            Path("segoeui.ttf"),
            Path("arial.ttf"),
        ]
    )
    for path in candidates:
        try:
            if path.exists():
                return ImageFont.truetype(str(path), size=size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _has_transparency(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA", "PA"):
        return True
    if img.mode == "P" and "transparency" in img.info:
        return True
    return False


def compute_bottom_bar_height(content_height: int, enabled: bool = True) -> int:
    """Calcula altura par da barra inferior para os controles de vídeo do Discord."""
    if not enabled or content_height <= 0:
        return 0
    bar_h = max(64, min(220, int(round(content_height * 0.15))))
    bar_h += bar_h % 2
    return bar_h


def draw_bottom_bar_strip(
    target: Image.Image,
    bar_h: int,
    color_hex: str = DEFAULT_BOTTOM_BAR_COLOR,
    text: str = "",
) -> None:
    """Desenha a barra inferior (cor personalizada + texto opcional com contraste automático)."""
    w, h = target.size
    bar_h = max(0, min(h // 2, int(bar_h)))
    if bar_h <= 0:
        return

    _norm_hex, rgb = parse_hex_color(color_hex)
    draw = ImageDraw.Draw(target)
    bar_y = h - bar_h
    draw.rectangle((0, bar_y, w, h), fill=rgb)

    luminance = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    divider = tuple(max(0, c - 36) for c in rgb) if luminance >= 150 else tuple(min(255, c + 30) for c in rgb)
    draw.line((0, bar_y, w, bar_y), fill=divider, width=1)

    clean_text = " ".join((text or "").replace("\r", " ").replace("\n", " ").split())
    if not clean_text:
        return

    max_w = max(80, int(w * 0.90))
    start_size = max(15, min(36, int(bar_h * 0.30)))
    min_size = 12
    chosen_font = load_font(min_size, bold=False)
    display_text = clean_text

    for size in range(start_size, min_size - 1, -2):
        font = load_font(size, bold=False)
        if _measure_text_width(draw, clean_text, font) <= max_w:
            chosen_font = font
            break
    else:
        while display_text and _measure_text_width(draw, display_text + "…", chosen_font) > max_w:
            display_text = display_text[:-1].rstrip()
        display_text = (display_text + "…") if display_text else "…"

    tbbox = draw.textbbox((0, 0), display_text, font=chosen_font)
    tw = tbbox[2] - tbbox[0]
    th = tbbox[3] - tbbox[1]
    tx = (w - tw) / 2 - tbbox[0]
    ty = bar_y + (bar_h - th) / 2 - tbbox[1]
    fg_hex = contrasting_text_hex(rgb, muted=True)
    draw.text((tx, ty), display_text, font=chosen_font, fill=fg_hex)


def prepare_content_frame_with_bar(
    source: Path | str | Image.Image,
    max_side: int = 1920,
    min_w: int = 540,
    min_h: int = 400,
    bottom_bar: bool = DEFAULT_BOTTOM_BAR,
    bottom_bar_color: str = DEFAULT_BOTTOM_BAR_COLOR,
    bottom_bar_text: str = DEFAULT_BOTTOM_BAR_TEXT,
) -> tuple[Image.Image, int]:
    """Normaliza a imagem para RGB par e opcionalmente adiciona barra inferior escura."""
    if isinstance(source, (str, Path)):
        with Image.open(source) as raw:
            if getattr(raw, "is_animated", False):
                raw.seek(0)
            img = ImageOps.exif_transpose(raw).copy()
    else:
        img = source.copy()

    if _has_transparency(img):
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (*COVER_BG_RGB, 255))
        img = Image.alpha_composite(bg, rgba).convert("RGB")
    else:
        img = img.convert("RGB")

    w, h = img.size
    longest = max(w, h)
    effective_max_h = int(max_side / 1.15) if bottom_bar else max_side
    if longest > max_side or (bottom_bar and h > effective_max_h):
        scale = min(max_side / w if w > 0 else 1.0, effective_max_h / h if h > 0 else 1.0)
        nw = max(2, int(round(w * scale)))
        nh = max(2, int(round(h * scale)))
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)
    elif longest < 720 and longest > 0:
        scale = min(2.0, 720 / longest)
        nw = max(2, int(round(w * scale)))
        nh = max(2, int(round(h * scale)))
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)

    w, h = img.size
    cw = max(w, min_w)
    ch = max(h, min_h)
    cw += cw % 2
    ch += ch % 2

    if (cw, ch) != (w, h):
        canvas = Image.new("RGB", (cw, ch), COVER_BG_RGB)
        canvas.paste(img, ((cw - w) // 2, (ch - h) // 2))
        img = canvas

    bar_h = compute_bottom_bar_height(ch, enabled=bottom_bar)
    if bar_h > 0:
        _norm_hex, bar_rgb = parse_hex_color(bottom_bar_color)
        padded = Image.new("RGB", (cw, ch + bar_h), bar_rgb)
        padded.paste(img, (0, 0))
        draw_bottom_bar_strip(padded, bar_h, color_hex=bottom_bar_color, text=bottom_bar_text)
        return padded, bar_h

    return img, 0


def prepare_content_frame(
    source: Path | str | Image.Image,
    max_side: int = 1920,
    min_w: int = 540,
    min_h: int = 400,
    bottom_bar: bool = DEFAULT_BOTTOM_BAR,
    bottom_bar_color: str = DEFAULT_BOTTOM_BAR_COLOR,
    bottom_bar_text: str = DEFAULT_BOTTOM_BAR_TEXT,
) -> Image.Image:
    """Normaliza a imagem de entrada para RGB com dimensões pares para H.264."""
    frame, _bar_h = prepare_content_frame_with_bar(
        source,
        max_side=max_side,
        min_w=min_w,
        min_h=min_h,
        bottom_bar=bottom_bar,
        bottom_bar_color=bottom_bar_color,
        bottom_bar_text=bottom_bar_text,
    )
    return frame


def _measure_text_width(draw: ImageDraw.ImageDraw, text: str, font) -> int:
    if not text:
        return 0
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0]


def _font_line_height(font, multiplier: float = 1.28) -> int:
    bbox = font.getbbox("ÁÉÍÓÚÃÕÇgpyq")
    raw_h = max(1, bbox[3] - bbox[1])
    return max(raw_h + 2, int(round(raw_h * multiplier)))


def wrap_text_to_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font,
    max_width: int,
) -> list[str]:
    """Quebra texto em linhas respeitando quebras explícitas e largura máxima em pixels."""
    max_width = max(24, int(max_width))
    lines: list[str] = []

    for paragraph in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        stripped = paragraph.strip()
        if not stripped:
            lines.append("")
            continue

        words = stripped.split()
        current = ""
        for word in words:
            candidate = word if not current else f"{current} {word}"
            if _measure_text_width(draw, candidate, font) <= max_width:
                current = candidate
                continue

            if current:
                lines.append(current)
                current = ""

            if _measure_text_width(draw, word, font) <= max_width:
                current = word
            else:
                # Palavra maior que a largura útil: quebra por caractere
                chunk = ""
                for ch in word:
                    test_chunk = chunk + ch
                    if chunk and _measure_text_width(draw, test_chunk, font) > max_width:
                        lines.append(chunk)
                        chunk = ch
                    else:
                        chunk = test_chunk
                current = chunk

        if current:
            lines.append(current)

    # Remove linhas vazias extras nas pontas
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def _fit_title_lines(
    draw: ImageDraw.ImageDraw,
    title: str,
    max_width: int,
    start_size: int,
    min_size: int = 20,
    max_lines: int = 2,
):
    clean = title.strip() or DEFAULT_TITLE
    for size in range(start_size, min_size - 1, -2):
        font = load_font(size, bold=True)
        lines = wrap_text_to_width(draw, clean, font, max_width)
        if len(lines) <= max_lines:
            return font, lines

    font = load_font(min_size, bold=True)
    lines = wrap_text_to_width(draw, clean, font, max_width)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and _measure_text_width(draw, last + "…", font) > max_width:
            last = last[:-1].rstrip()
        lines[-1] = (last + "…") if last else "…"
    return font, lines


def _draw_crisp_badge(
    target: Image.Image,
    center_x: int,
    top_y: int,
    diameter: int,
    badge_text: str = "+18",
    accent_hex: str = COVER_ACCENT_HEX,
    ring_hex: str = COVER_ACCENT_RING_HEX,
    fg_hex: str = COVER_TEXT_HEX,
) -> None:
    """Desenha selo circular com supersampling 2x para bordas suaves."""
    scale = 2
    outer_pad = max(6, diameter // 10)
    box_size = (diameter + outer_pad * 2) * scale
    patch = Image.new("RGBA", (box_size, box_size), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(patch)

    # Anel externo suave
    pdraw.ellipse(
        (0, 0, box_size - 1, box_size - 1),
        fill=ring_hex,
    )
    inner_margin = outer_pad * scale
    pdraw.ellipse(
        (inner_margin, inner_margin, box_size - 1 - inner_margin, box_size - 1 - inner_margin),
        fill=accent_hex,
    )

    # Texto do selo escalado conforme o comprimento e centralizado opticamente
    label = badge_text.strip() or "+18"
    if len(label) <= 1:
        ratio = 0.50
    elif len(label) == 2:
        ratio = 0.45
    else:
        ratio = 0.40
    font = load_font(int(diameter * ratio * scale), bold=True)
    bbox = pdraw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (box_size - tw) / 2 - bbox[0]
    ty = (box_size - th) / 2 - bbox[1]
    pdraw.text((tx, ty), label, font=font, fill=fg_hex)

    final_dim = diameter + outer_pad * 2
    patch_small = patch.resize((final_dim, final_dim), Image.Resampling.LANCZOS)
    target.paste(patch_small, (center_x - final_dim // 2, top_y - outer_pad), patch_small)


def _measure_comment_block_height(lines: list[str], line_height: int, glyph_height: int) -> int:
    """Calcula a altura óptica exata do bloco de comentário sem sobra extra na última linha."""
    if not lines:
        return 0
    total = 0
    last_idx = len(lines) - 1
    for idx, line in enumerate(lines):
        if idx == last_idx:
            total += glyph_height if line else int(line_height * 0.7)
        else:
            total += line_height if line else int(line_height * 0.7)
    return total


def _font_glyph_height(font) -> int:
    bbox = font.getbbox("ÁÉÍÓÚÃÕÇgpyq")
    return max(1, bbox[3] - bbox[1])


def _draw_preview_play_overlay(img: Image.Image, bottom_bar_ratio: float = 0.0) -> Image.Image:
    """Desenha guias translúcidos (Play e barra inferior do Discord) apenas na prévia da GUI."""
    w, h = img.size
    base = img.convert("RGBA")

    if bottom_bar_ratio > 0.0:
        bar_px = max(14, int(round(h * bottom_bar_ratio)))
        bar_y = h - bar_px
        bar_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bdraw = ImageDraw.Draw(bar_layer)
        bdraw.rectangle((0, bar_y, w, h), fill=(0, 0, 0, 118))
        bdraw.line((0, bar_y, w, bar_y), fill=(255, 255, 255, 38), width=1)

        # Linha sutil da barra de progresso e controles simulados
        pad_x = max(10, int(w * 0.04))
        scrub_y = bar_y + max(6, int(bar_px * 0.30))
        bdraw.line((pad_x, scrub_y, w - pad_x, scrub_y), fill=(255, 255, 255, 75), width=2)
        prog_x = pad_x + int((w - pad_x * 2) * 0.28)
        bdraw.line((pad_x, scrub_y, prog_x, scrub_y), fill=(88, 101, 242, 185), width=2)
        knob_r = max(3, min(5, bar_px // 9))
        bdraw.ellipse((prog_x - knob_r, scrub_y - knob_r, prog_x + knob_r, scrub_y + knob_r), fill=(255, 255, 255, 200))

        ctrl_y = bar_y + int(bar_px * 0.68)
        btn_r = max(3, min(5, bar_px // 8))
        bdraw.ellipse((pad_x, ctrl_y - btn_r, pad_x + btn_r * 2, ctrl_y + btn_r), outline=(255, 255, 255, 110), width=1)
        bdraw.rectangle(
            (w - pad_x - btn_r * 2, ctrl_y - btn_r, w - pad_x, ctrl_y + btn_r),
            outline=(255, 255, 255, 110),
            width=1,
        )
        base = Image.alpha_composite(base, bar_layer)

    diam = max(32, min(64, int(min(w, h) * 0.18)))
    scale = 2
    box = diam * scale
    patch = Image.new("RGBA", (box, box), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(patch)

    pdraw.ellipse(
        (0, 0, box - 1, box - 1),
        fill=(0, 0, 0, 128),
        outline=(255, 255, 255, 65),
        width=max(2, scale),
    )

    # Triângulo Play centralizado opticamente
    tri_h = box * 0.42
    tri_w = tri_h * 0.86
    cx = box / 2 + box * 0.045
    cy = box / 2
    points = [
        (cx - tri_w / 2, cy - tri_h / 2),
        (cx - tri_w / 2, cy + tri_h / 2),
        (cx + tri_w / 2, cy),
    ]
    pdraw.polygon(points, fill=(255, 255, 255, 175))

    overlay = patch.resize((diam, diam), Image.Resampling.LANCZOS)
    base.paste(overlay, ((w - diam) // 2, (h - diam) // 2), overlay)
    return base.convert("RGB")


def _draw_video_pill_badge(
    target: Image.Image,
    right_x: int,
    top_y: int,
    s: int,
    accent_hex: str,
    duration: float | None = None,
) -> None:
    """Desenha um selo '▶ VÍDEO • 0:12' discreto e nítido no canto superior direito da capa."""
    dur_label = format_media_duration(duration)
    label = f"VÍDEO • {dur_label}" if dur_label else "VÍDEO"

    font_size = max(12, min(22, int(s * 0.025)))
    font = load_font(font_size, bold=True)
    probe_draw = ImageDraw.Draw(target)
    tbbox = probe_draw.textbbox((0, 0), label, font=font)
    tw = tbbox[2] - tbbox[0]
    th = tbbox[3] - tbbox[1]

    pad_x = max(10, int(font_size * 0.65))
    pad_y = max(6, int(font_size * 0.42))
    tri_size = max(10, int(th * 0.88))
    tri_gap = max(6, int(font_size * 0.42))

    pill_w = pad_x * 2 + tri_size + tri_gap + tw
    pill_h = max(th + pad_y * 2, tri_size + pad_y * 2)
    radius = pill_h // 2

    # Supersampling 2x para bordas suaves do triângulo e do contorno
    scale = 2
    patch = Image.new("RGBA", (pill_w * scale, pill_h * scale), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(patch)
    pdraw.rounded_rectangle(
        (0, 0, pill_w * scale - 1, pill_h * scale - 1),
        radius=radius * scale,
        fill=(18, 19, 24, 232),
        outline=accent_hex,
        width=max(2, scale),
    )

    tx1 = pad_x * scale
    tcy = (pill_h * scale) / 2
    th_s = tri_size * scale
    tw_s = th_s * 0.84
    pdraw.polygon(
        [
            (tx1, tcy - th_s / 2),
            (tx1, tcy + th_s / 2),
            (tx1 + tw_s, tcy),
        ],
        fill=accent_hex,
    )

    font_s = load_font(font_size * scale, bold=True)
    tbbox_s = pdraw.textbbox((0, 0), label, font=font_s)
    text_x = (pad_x + tri_size + tri_gap) * scale - tbbox_s[0]
    text_y = (pill_h * scale - (tbbox_s[3] - tbbox_s[1])) / 2 - tbbox_s[1]
    pdraw.text((text_x, text_y), label, font=font_s, fill=COVER_TEXT_HEX)

    pill = patch.resize((pill_w, pill_h), Image.Resampling.LANCZOS)
    target.paste(pill, (right_x - pill_w, top_y), pill)


def render_cover_frame(
    content_img: Image.Image,
    title: str | None = None,
    comment: str = "",
    blur_bg: bool = DEFAULT_BLUR_BG,
    mode: str = DEFAULT_MODE,
    comment_font_size: int | None = None,
    bottom_bar_h: int = 0,
    bottom_bar_color: str = DEFAULT_BOTTOM_BAR_COLOR,
    bottom_bar_text: str = DEFAULT_BOTTOM_BAR_TEXT,
    is_video: bool = False,
    video_duration: float | None = None,
) -> Image.Image:
    """Gera o frame inicial (capa censurada) mantendo o centro e a barra inferior livres."""
    mode_cfg = get_cover_mode(mode)
    effective_title = (title if title is not None else mode_cfg.default_title).strip() or mode_cfg.default_title

    w, h = content_img.size
    s = min(w, h)
    bar_h = max(0, min(h // 2, int(bottom_bar_h)))

    # Fundo
    if blur_bg:
        radius = max(24, s // 14)
        src_for_blur = (
            content_img.crop((0, 0, w, max(2, h - bar_h))).resize((w, h), Image.Resampling.BILINEAR)
            if bar_h > 0
            else content_img
        )
        blurred = src_for_blur.filter(ImageFilter.GaussianBlur(radius=radius)).convert("RGBA")
        overlay = Image.new("RGBA", (w, h), (12, 13, 16, 212))
        cover = Image.alpha_composite(blurred, overlay).convert("RGB")
    else:
        cover = Image.new("RGB", (w, h), COVER_BG_RGB)

    draw = ImageDraw.Draw(cover)

    # Painel de fundo sutil com borda discreta
    outer_margin = max(16, int(s * 0.04))
    panel_bottom = max(outer_margin + 20, h - bar_h - max(6, outer_margin // 2)) if bar_h > 0 else (h - outer_margin)
    panel_rect = (outer_margin, outer_margin, w - outer_margin, panel_bottom)
    panel_radius = max(12, int(s * 0.032))
    if not blur_bg:
        draw.rounded_rectangle(
            panel_rect,
            radius=panel_radius,
            fill=COVER_PANEL_HEX,
            outline=COVER_BORDER_HEX,
            width=max(1, s // 360),
        )
    else:
        draw.rounded_rectangle(
            panel_rect,
            radius=panel_radius,
            outline="#3b3d45",
            width=max(1, s // 360),
        )

    inner_w = int((w - outer_margin * 2) * 0.88)
    inner_pad_y = max(14, int(s * 0.036))
    top_limit = outer_margin + inner_pad_y
    has_comment = bool(comment.strip())
    cx = w // 2

    # Zona central reservada ao botão Play do Discord
    play_radius = min(int(h * 0.15), max(int(h * 0.115), int(s * 0.12)))
    play_top = h // 2 - play_radius
    play_bottom = h // 2 + play_radius
    if bar_h > 0:
        bar_gap = max(12, int(s * 0.022))
        bottom_limit = max(play_bottom + 80, (h - bar_h) - bar_gap)
    else:
        bottom_limit = h - outer_margin - inner_pad_y
    top_avail_h = max(80, play_top - top_limit)
    bottom_avail_h = max(80, bottom_limit - play_bottom)

    if is_video:
        pill_inset = max(12, int(s * 0.028))
        _draw_video_pill_badge(
            cover,
            w - outer_margin - pill_inset,
            outer_margin + pill_inset,
            s,
            accent_hex=mode_cfg.accent_hex,
            duration=video_duration,
        )

    subtitle_text = "Vídeo • Clique para reproduzir" if is_video else DEFAULT_SUBTITLE
    sub_font_size = max(14, min(28, int(min(s * 0.030, top_avail_h * 0.16))))
    sub_font = load_font(sub_font_size, bold=False)
    sub_lines = wrap_text_to_width(draw, subtitle_text, sub_font, inner_w)
    sub_lh = _font_line_height(sub_font, 1.2)
    sub_block_h = len(sub_lines) * sub_lh

    # -------------------------------------------------------------------------
    # Zona superior: selo do modo + título (+ subtítulo quando há comentário)
    # -------------------------------------------------------------------------
    if top_avail_h >= 165:
        badge_diam = max(56, min(148, int(min(s * 0.18, top_avail_h * 0.46))))
        gap_badge_title = max(8, int(min(s * 0.026, top_avail_h * 0.07)))
        gap_title_sub = max(5, int(min(s * 0.014, top_avail_h * 0.04)))
        title_start = max(24, min(64, int(min(s * 0.068, top_avail_h * 0.24))))
        title_min = max(18, int(s * 0.032))

        title_font, title_lines = _fit_title_lines(
            draw,
            effective_title,
            max_width=inner_w,
            start_size=title_start,
            min_size=title_min,
            max_lines=2,
        )
        title_lh = _font_line_height(title_font, 1.15)
        title_block_h = len(title_lines) * title_lh

        top_sub_h = (gap_title_sub + sub_block_h) if has_comment else 0
        header_h = badge_diam + gap_badge_title + title_block_h + top_sub_h

        # Garante que títulos de 2 linhas nunca invadam a zona do botão Play
        if header_h > top_avail_h:
            overflow = header_h - top_avail_h
            shrink = min(overflow, max(0, badge_diam - 48))
            badge_diam -= shrink
            header_h -= shrink
        if header_h > top_avail_h:
            gap_badge_title = max(6, gap_badge_title - (header_h - top_avail_h))
            header_h = badge_diam + gap_badge_title + title_block_h + top_sub_h
        if header_h > top_avail_h:
            for tsize in range(getattr(title_font, "size", title_start) - 2, title_min - 1, -2):
                tf = load_font(tsize, bold=True)
                tl = wrap_text_to_width(draw, effective_title, tf, inner_w)[:2]
                tlh = _font_line_height(tf, 1.12)
                cand_h = badge_diam + gap_badge_title + len(tl) * tlh + top_sub_h
                title_font, title_lines, title_lh, header_h = tf, tl, tlh, cand_h
                if cand_h <= top_avail_h:
                    break

        y = top_limit + min(int(h * 0.05), max(0, (top_avail_h - header_h) // 2))

        _draw_crisp_badge(
            cover,
            cx,
            y,
            badge_diam,
            badge_text=mode_cfg.badge_text,
            accent_hex=mode_cfg.accent_hex,
            ring_hex=mode_cfg.ring_hex,
            fg_hex=mode_cfg.badge_fg_hex,
        )
        y += badge_diam + gap_badge_title

        for line in title_lines:
            bbox = draw.textbbox((0, 0), line, font=title_font)
            tw = bbox[2] - bbox[0]
            draw.text((cx - tw / 2 - bbox[0], y - bbox[1]), line, font=title_font, fill=COVER_TEXT_HEX)
            y += title_lh

        if has_comment:
            y += gap_title_sub
            for line in sub_lines:
                bbox = draw.textbbox((0, 0), line, font=sub_font)
                tw = bbox[2] - bbox[0]
                draw.text((cx - tw / 2 - bbox[0], y - bbox[1]), line, font=sub_font, fill=COVER_MUTED_HEX)
                y += sub_lh
    else:
        # Cabeçalho compacto horizontal para imagens baixas/largas (ex.: 600x400)
        badge_diam = max(52, min(92, int(top_avail_h * 0.72)))
        h_gap = max(14, int(s * 0.036))
        max_text_w = max(120, inner_w - badge_diam - h_gap)
        title_start = max(22, min(46, int(top_avail_h * 0.36)))
        title_font, title_lines = _fit_title_lines(
            draw,
            effective_title,
            max_width=max_text_w,
            start_size=title_start,
            min_size=18,
            max_lines=1 if has_comment else 2,
        )
        title_lh = _font_line_height(title_font, 1.12)
        title_glyph = _font_glyph_height(title_font)
        title_block_h = (len(title_lines) - 1) * title_lh + title_glyph

        if has_comment:
            c_sub_font = load_font(max(13, min(20, int(top_avail_h * 0.16))), bold=False)
            c_sub_lines = wrap_text_to_width(draw, subtitle_text, c_sub_font, max_text_w)[:1]
            c_sub_lh = _font_glyph_height(c_sub_font)
            sub_gap = max(4, int(top_avail_h * 0.06))
            text_block_h = title_block_h + sub_gap + c_sub_lh
            sub_w = max((_measure_text_width(draw, ln, c_sub_font) for ln in c_sub_lines), default=0)
        else:
            c_sub_font = None
            c_sub_lines = []
            sub_gap = 0
            text_block_h = title_block_h
            sub_w = 0

        title_w = max((_measure_text_width(draw, ln, title_font) for ln in title_lines), default=0)
        text_w = max(title_w, sub_w)
        group_w = badge_diam + h_gap + text_w
        group_x = (w - group_w) // 2
        row_h = max(badge_diam, text_block_h)
        row_y = top_limit + max(0, (top_avail_h - row_h) // 2)

        _draw_crisp_badge(
            cover,
            group_x + badge_diam // 2,
            row_y + (row_h - badge_diam) // 2,
            badge_diam,
            badge_text=mode_cfg.badge_text,
            accent_hex=mode_cfg.accent_hex,
            ring_hex=mode_cfg.ring_hex,
            fg_hex=mode_cfg.badge_fg_hex,
        )

        tx = group_x + badge_diam + h_gap
        ty = row_y + (row_h - text_block_h) // 2
        for idx, line in enumerate(title_lines):
            bbox = draw.textbbox((0, 0), line, font=title_font)
            draw.text((tx - bbox[0], ty - bbox[1]), line, font=title_font, fill=COVER_TEXT_HEX)
            ty += title_lh if idx < len(title_lines) - 1 else title_glyph

        if c_sub_font is not None and c_sub_lines:
            ty += sub_gap
            sbbox = draw.textbbox((0, 0), c_sub_lines[0], font=c_sub_font)
            draw.text((tx - sbbox[0], ty - sbbox[1]), c_sub_lines[0], font=c_sub_font, fill=COVER_MUTED_HEX)

    # -------------------------------------------------------------------------
    # Zona inferior: card ancorado embaixo (cresce para cima) ou subtítulo
    # -------------------------------------------------------------------------
    if not has_comment:
        y = play_bottom + max(0, (bottom_avail_h - sub_block_h) // 2)
        for line in sub_lines:
            bbox = draw.textbbox((0, 0), line, font=sub_font)
            tw = bbox[2] - bbox[0]
            draw.text((cx - tw / 2 - bbox[0], y - bbox[1]), line, font=sub_font, fill=COVER_MUTED_HEX)
            y += sub_lh
        if bar_h > 0:
            draw_bottom_bar_strip(cover, bar_h, color_hex=bottom_bar_color, text=bottom_bar_text)
        return cover

    # Card de comentário ancorado em bottom_limit, limitado por play_bottom
    card_w = min(inner_w, max(400, int(w * 0.84)))
    card_pad_x = max(18, int(s * 0.034))
    card_pad_y = max(14, int(s * 0.025))
    accent_bar_w = max(5, int(s * 0.008))
    comment_text_max_w = max(120, card_w - card_pad_x * 2 - accent_bar_w - 10)

    label_font = load_font(max(13, min(24, int(min(s * 0.025, bottom_avail_h * 0.14)))), bold=True)
    label_lh = _font_glyph_height(label_font)
    label_gap = max(6, int(s * 0.014))

    max_card_h = max(80, bottom_avail_h)
    auto_min = max(15, int(s * 0.024))

    if comment_font_size is None:
        comment_start = max(28, min(72, int(s * 0.068)))
        comment_min = min(auto_min, comment_start)
    else:
        requested = max(14, min(140, int(comment_font_size)))
        comment_start = requested
        comment_min = min(auto_min, requested)

    comment_font = None
    comment_lines: list[str] = []
    comment_lh = 0
    card_h = 0

    for csize in range(comment_start, comment_min - 1, -2):
        cfont = load_font(csize, bold=False)
        clines = wrap_text_to_width(draw, comment, cfont, comment_text_max_w)
        clh = _font_line_height(cfont, 1.26)
        cglyph = _font_glyph_height(cfont)
        block_h = _measure_comment_block_height(clines, clh, cglyph)
        ch = card_pad_y * 2 + label_lh + label_gap + block_h
        if ch <= max_card_h:
            comment_font = cfont
            comment_lines = clines
            comment_lh = clh
            card_h = ch
            break

    if comment_font is None:
        comment_font = load_font(comment_min, bold=False)
        comment_lh = _font_line_height(comment_font, 1.24)
        cglyph = _font_glyph_height(comment_font)
        available_text_h = max(cglyph, max_card_h - card_pad_y * 2 - label_lh - label_gap)
        max_lines = max(1, 1 + (available_text_h - cglyph) // comment_lh)
        clines = wrap_text_to_width(draw, comment, comment_font, comment_text_max_w)
        if len(clines) > max_lines:
            clines = clines[:max_lines]
            last = clines[-1]
            while last and _measure_text_width(draw, last + "…", comment_font) > comment_text_max_w:
                last = last[:-1].rstrip()
            clines[-1] = (last + "…") if last else "…"
        comment_lines = clines
        block_h = _measure_comment_block_height(comment_lines, comment_lh, cglyph)
        card_h = min(max_card_h, card_pad_y * 2 + label_lh + label_gap + block_h)

    card_x1 = (w - card_w) // 2
    card_y2 = bottom_limit
    card_y1 = card_y2 - card_h
    card_x2 = card_x1 + card_w
    card_radius = max(10, int(s * 0.022))

    draw.rounded_rectangle(
        (card_x1, card_y1, card_x2, card_y2),
        radius=card_radius,
        fill=COVER_CARD_HEX,
        outline=COVER_BORDER_HEX,
        width=max(1, s // 420),
    )

    # Barra lateral esquerda colorida conforme o modo
    stripe_x1 = card_x1 + max(4, accent_bar_w // 2)
    stripe_y1 = card_y1 + max(8, card_radius // 2)
    stripe_x2 = stripe_x1 + accent_bar_w
    stripe_y2 = card_y2 - max(8, card_radius // 2)
    draw.rounded_rectangle(
        (stripe_x1, stripe_y1, stripe_x2, stripe_y2),
        radius=max(2, accent_bar_w // 2),
        fill=mode_cfg.accent_hex,
    )

    text_x = stripe_x2 + card_pad_x - max(4, accent_bar_w // 2)
    text_y = card_y1 + card_pad_y

    lbbox = draw.textbbox((0, 0), mode_cfg.info_label, font=label_font)
    draw.text(
        (text_x - lbbox[0], text_y - lbbox[1]),
        mode_cfg.info_label,
        font=label_font,
        fill=mode_cfg.accent_hex,
    )
    text_y += label_lh + label_gap

    for line in comment_lines:
        if not line:
            text_y += int(comment_lh * 0.7)
            continue
        cbbox = draw.textbbox((0, 0), line, font=comment_font)
        draw.text(
            (text_x - cbbox[0], text_y - cbbox[1]),
            line,
            font=comment_font,
            fill=COVER_TEXT_HEX,
        )
        text_y += comment_lh

    if bar_h > 0:
        draw_bottom_bar_strip(cover, bar_h, color_hex=bottom_bar_color, text=bottom_bar_text)

    return cover


# =============================================================================
# 2. Codificador de Vídeo MP4 compatível com Discord (FFmpeg)
# =============================================================================


def find_ffmpeg() -> str | None:
    """Procura FFmpeg local (./bin), embutido (imageio-ffmpeg) ou no PATH do sistema."""
    if LOCAL_FFMPEG_PATH.is_file():
        return str(LOCAL_FFMPEG_PATH)

    try:
        import imageio_ffmpeg  # type: ignore[import-not-found]

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return exe
    except Exception:
        pass

    return shutil.which("ffmpeg")


def download_ffmpeg_to_local(progress_cb: Callable[[str], None] | None = None) -> str:
    """Baixa o FFmpeg oficial (build essentials) para ./bin/ffmpeg.exe no Windows."""
    if sys.platform != "win32":
        raise RuntimeError(
            "Download automático de FFmpeg está disponível apenas no Windows. "
            "Instale o pacote imageio-ffmpeg ou o FFmpeg no sistema."
        )

    LOCAL_FFMPEG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if progress_cb:
        progress_cb("Baixando FFmpeg automaticamente… (apenas na primeira vez)")

    with tempfile.TemporaryDirectory(prefix="ffmpeg_dl_") as tmp_dir_str:
        zip_path = Path(tmp_dir_str) / "ffmpeg.zip"

        def _reporthook(block_num: int, block_size: int, total_size: int) -> None:
            if not progress_cb or total_size <= 0:
                return
            downloaded = min(total_size, block_num * block_size)
            pct = int(downloaded * 100 / total_size)
            if block_num % 40 == 0 or downloaded >= total_size:
                progress_cb(f"Baixando FFmpeg… {pct}%")

        urllib.request.urlretrieve(FFMPEG_DOWNLOAD_URL, str(zip_path), reporthook=_reporthook)

        if progress_cb:
            progress_cb("Extraindo ffmpeg.exe…")

        tmp_exe = LOCAL_FFMPEG_PATH.with_suffix(".exe.tmp")
        with zipfile.ZipFile(zip_path, "r") as zf:
            match = next(
                (name for name in zf.namelist() if name.lower().endswith("/bin/ffmpeg.exe")),
                None,
            )
            if not match:
                raise RuntimeError("Arquivo ffmpeg.exe não encontrado no pacote baixado.")
            with zf.open(match) as src, open(tmp_exe, "wb") as dst:
                shutil.copyfileobj(src, dst)

        os.replace(str(tmp_exe), str(LOCAL_FFMPEG_PATH))

    return str(LOCAL_FFMPEG_PATH)


def ensure_ffmpeg(progress_cb: Callable[[str], None] | None = None) -> str:
    """Garante um executável FFmpeg disponível, baixando automaticamente se necessário."""
    exe = find_ffmpeg()
    if exe:
        return exe
    return download_ffmpeg_to_local(progress_cb=progress_cb)


@dataclass
class VideoInfo:
    duration: float | None = None
    fps: float = float(DEFAULT_FPS)
    has_audio: bool = False


def probe_video_info(video_path: Path | str, ffmpeg_path: str | None = None) -> VideoInfo:
    """Lê duração, fps e presença de áudio usando apenas o executável ffmpeg (sem ffprobe)."""
    ffmpeg_exe = ffmpeg_path or find_ffmpeg()
    if not ffmpeg_exe:
        return VideoInfo()

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [ffmpeg_exe, "-hide_banner", "-i", str(video_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        info_text = proc.stderr or ""
    except OSError:
        return VideoInfo()

    duration: float | None = None
    m_dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", info_text)
    if m_dur:
        hours, mins, secs = int(m_dur.group(1)), int(m_dur.group(2)), float(m_dur.group(3))
        duration = hours * 3600 + mins * 60 + secs

    fps = float(DEFAULT_FPS)
    m_fps = re.search(r"Stream\s+#0:.*Video:.*?(\d+(?:\.\d+)?)\s+fps", info_text)
    if m_fps:
        try:
            fps = max(15.0, min(60.0, float(m_fps.group(1))))
        except ValueError:
            fps = float(DEFAULT_FPS)

    has_audio = bool(re.search(r"Stream\s+#0:.*Audio:", info_text))
    return VideoInfo(duration=duration, fps=fps, has_audio=has_audio)


def extract_video_frame(
    video_path: Path | str,
    duration: float | None = None,
    ffmpeg_path: str | None = None,
) -> Image.Image:
    """Extrai um frame representativo do vídeo como PIL.Image RGB."""
    ffmpeg_exe = ffmpeg_path or ensure_ffmpeg()
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    timestamps: list[float] = []
    if duration is not None and duration > 0.3:
        timestamps.append(min(1.0, duration * 0.2))
    timestamps.append(0.0)

    for ts in timestamps:
        cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "error"]
        if ts > 0.0:
            cmd.extend(["-ss", f"{ts:.3f}"])
        cmd.extend(["-i", str(video_path), "-vframes", "1", "-f", "image2pipe", "-vcodec", "png", "-"])
        proc = subprocess.run(cmd, capture_output=True, creationflags=creationflags)
        if proc.returncode == 0 and proc.stdout:
            with Image.open(io.BytesIO(proc.stdout)) as raw:
                return raw.convert("RGB").copy()

    raise RuntimeError(f"Não foi possível extrair um frame do vídeo: {Path(video_path).name}")


def create_censored_video_from_video(
    video_path: Path | str,
    output_path: Path | str,
    title: str | None = None,
    comment: str = "",
    cover_duration: float = DEFAULT_COVER_DURATION,
    blur_bg: bool = DEFAULT_BLUR_BG,
    mode: str = DEFAULT_MODE,
    comment_font_size: int | None = None,
    ffmpeg_path: str | None = None,
    progress_cb: Callable[[str], None] | None = None,
    bottom_bar: bool = False,
    bottom_bar_color: str = DEFAULT_BOTTOM_BAR_COLOR,
    bottom_bar_text: str = DEFAULT_BOTTOM_BAR_TEXT,
) -> Path:
    """Adiciona a capa de aviso (+ indicador VÍDEO) no início de um vídeo preservando áudio, sem barra inferior."""
    _ = (bottom_bar, bottom_bar_color, bottom_bar_text)
    ffmpeg_exe = ffmpeg_path or ensure_ffmpeg(progress_cb=progress_cb)
    src_path = Path(video_path)
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cover_dur = max(0.1, float(cover_duration))
    vinfo = probe_video_info(src_path, ffmpeg_path=ffmpeg_exe)
    target_fps = max(15, min(60, int(round(vinfo.fps))))

    sample_frame = extract_video_frame(src_path, duration=vinfo.duration, ffmpeg_path=ffmpeg_exe)
    sample_padded, _ = prepare_content_frame_with_bar(
        sample_frame,
        bottom_bar=False,
    )
    total_w, total_h = sample_padded.size

    cover_img = render_cover_frame(
        sample_padded,
        title=title,
        comment=comment,
        blur_bg=blur_bg,
        mode=mode,
        comment_font_size=comment_font_size,
        bottom_bar_h=0,
        is_video=True,
        video_duration=vinfo.duration,
    )

    with tempfile.TemporaryDirectory(prefix="imgcensor_vid_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        cover_path = tmp_dir / "cover.png"
        tmp_out = tmp_dir / "output.mp4"
        cover_img.save(cover_path, format="PNG")

        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-loop",
            "1",
            "-t",
            f"{cover_dur:.3f}",
            "-framerate",
            str(target_fps),
            "-i",
            str(cover_path),
            "-i",
            str(src_path),
        ]

        sil_idx: int | None = None
        if vinfo.has_audio:
            cmd.extend(
                [
                    "-f",
                    "lavfi",
                    "-t",
                    f"{cover_dur:.3f}",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=48000",
                ]
            )
            sil_idx = 2

        filters: list[str] = [
            f"[0:v]fps={target_fps},setsar=1,format=yuv420p[v0]",
            f"[1:v]scale={total_w}:{total_h}:force_original_aspect_ratio=decrease,"
            f"pad={total_w}:{total_h}:(ow-iw)/2:(oh-ih)/2:color={COVER_BG_HEX},"
            f"fps={target_fps},setsar=1,format=yuv420p[v1]",
        ]

        if sil_idx is not None:
            filters.append(f"[{sil_idx}:a]aformat=sample_fmts=fltp:channel_layouts=stereo[a0]")
            filters.append("[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a1]")
            filters.append("[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
        else:
            filters.append("[v0][v1]concat=n=2:v=1:a=0[v]")

        cmd.extend(["-filter_complex", ";".join(filters), "-map", "[v]"])
        if sil_idx is not None:
            cmd.extend(["-map", "[a]", "-c:a", "aac", "-b:a", "128k"])

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-profile:v",
                "main",
                "-level",
                "4.0",
                "-preset",
                "fast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(tmp_out),
            ]
        )

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        if proc.returncode != 0 or not tmp_out.exists():
            stderr = (proc.stderr or "").strip()
            raise RuntimeError(f"Falha ao processar vídeo com FFmpeg.\n{stderr}")

        shutil.move(str(tmp_out), str(out_path))

    return out_path


def create_censored_video(
    source: Path | str | Image.Image,
    output_path: Path | str,
    title: str | None = None,
    comment: str = "",
    cover_duration: float = DEFAULT_COVER_DURATION,
    image_duration: float = DEFAULT_IMAGE_DURATION,
    blur_bg: bool = DEFAULT_BLUR_BG,
    fps: int = DEFAULT_FPS,
    mode: str = DEFAULT_MODE,
    comment_font_size: int | None = None,
    ffmpeg_path: str | None = None,
    progress_cb: Callable[[str], None] | None = None,
    bottom_bar: bool = DEFAULT_BOTTOM_BAR,
    bottom_bar_color: str = DEFAULT_BOTTOM_BAR_COLOR,
    bottom_bar_text: str = DEFAULT_BOTTOM_BAR_TEXT,
) -> Path:
    """Gera um vídeo MP4 curto para imagem, ou adiciona a capa no início de um vídeo."""
    if isinstance(source, (str, Path)) and is_video_path(source):
        return create_censored_video_from_video(
            video_path=source,
            output_path=output_path,
            title=title,
            comment=comment,
            cover_duration=cover_duration,
            blur_bg=blur_bg,
            mode=mode,
            comment_font_size=comment_font_size,
            ffmpeg_path=ffmpeg_path,
            progress_cb=progress_cb,
            bottom_bar=False,
            bottom_bar_color=bottom_bar_color,
            bottom_bar_text=bottom_bar_text,
        )

    ffmpeg_exe = ffmpeg_path or ensure_ffmpeg(progress_cb=progress_cb)

    cover_dur = max(0.1, float(cover_duration))
    img_dur = max(0.5, float(image_duration))
    fps = max(1, int(fps))

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    content_img, bar_h = prepare_content_frame_with_bar(
        source,
        bottom_bar=bottom_bar,
        bottom_bar_color=bottom_bar_color,
        bottom_bar_text=bottom_bar_text,
    )
    cover_img = render_cover_frame(
        content_img,
        title=title,
        comment=comment,
        blur_bg=blur_bg,
        mode=mode,
        comment_font_size=comment_font_size,
        bottom_bar_h=bar_h,
        bottom_bar_color=bottom_bar_color,
        bottom_bar_text=bottom_bar_text,
    )

    with tempfile.TemporaryDirectory(prefix="imgcensor_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        cover_path = tmp_dir / "cover.png"
        content_path = tmp_dir / "content.png"
        tmp_out = tmp_dir / "output.mp4"

        cover_img.save(cover_path, format="PNG")
        content_img.save(content_path, format="PNG")

        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-loop",
            "1",
            "-t",
            f"{cover_dur:.3f}",
            "-framerate",
            str(fps),
            "-i",
            str(cover_path),
            "-loop",
            "1",
            "-t",
            f"{img_dur:.3f}",
            "-framerate",
            str(fps),
            "-i",
            str(content_path),
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p[v]",
            "-map",
            "[v]",
            "-c:v",
            "libx264",
            "-profile:v",
            "main",
            "-level",
            "4.0",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-tune",
            "stillimage",
            "-r",
            str(fps),
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(tmp_out),
        ]

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        if proc.returncode != 0 or not tmp_out.exists():
            stderr = (proc.stderr or "").strip()
            raise RuntimeError(f"Falha ao codificar vídeo com FFmpeg.\n{stderr}")

        shutil.move(str(tmp_out), str(out_path))

    return out_path


# =============================================================================
# 3. Auxiliares Nativos do Windows (64-bit safe, Drag&Drop, Clipboard, Tray & Hotkey)
# =============================================================================

IS_WINDOWS = sys.platform == "win32"

# Constantes e helpers puros de atalho global (Win32 VK)
_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_SHIFT = 0x0004
_MOD_WIN = 0x0008
_MOD_NOREPEAT = 0x4000

_HOTKEY_MOD_ALIASES: dict[str, tuple[int, str]] = {
    "ctrl": (_MOD_CONTROL, "Ctrl"),
    "control": (_MOD_CONTROL, "Ctrl"),
    "alt": (_MOD_ALT, "Alt"),
    "shift": (_MOD_SHIFT, "Shift"),
    "win": (_MOD_WIN, "Win"),
    "super": (_MOD_WIN, "Win"),
    "meta": (_MOD_WIN, "Win"),
}
_HOTKEY_MOD_ORDER: tuple[tuple[int, str], ...] = (
    (_MOD_CONTROL, "Ctrl"),
    (_MOD_ALT, "Alt"),
    (_MOD_SHIFT, "Shift"),
    (_MOD_WIN, "Win"),
)

_HOTKEY_NAME_TO_VK: dict[str, int] = {}
_VK_TO_HOTKEY_NAME: dict[int, str] = {}

for _code in range(0x41, 0x5B):  # A-Z
    _ch = chr(_code)
    _HOTKEY_NAME_TO_VK[_ch.lower()] = _code
    _VK_TO_HOTKEY_NAME[_code] = _ch

for _code in range(0x30, 0x3A):  # 0-9
    _ch = chr(_code)
    _HOTKEY_NAME_TO_VK[_ch] = _code
    _VK_TO_HOTKEY_NAME[_code] = _ch

for _idx in range(1, 13):  # F1-F12
    _vk = 0x6F + _idx
    _name = f"F{_idx}"
    _HOTKEY_NAME_TO_VK[_name.lower()] = _vk
    _VK_TO_HOTKEY_NAME[_vk] = _name

_SPECIAL_HOTKEYS: list[tuple[str, int, tuple[str, ...]]] = [
    ("Insert", 0x2D, ("insert", "ins")),
    ("Delete", 0x2E, ("delete", "del")),
    ("Home", 0x24, ("home",)),
    ("End", 0x23, ("end",)),
    ("PageUp", 0x21, ("pageup", "pgup", "prior")),
    ("PageDown", 0x22, ("pagedown", "pgdn", "next")),
    ("Space", 0x20, ("space", "spacebar")),
    ("Tab", 0x09, ("tab",)),
    ("Enter", 0x0D, ("enter", "return")),
    ("Backspace", 0x08, ("backspace", "bksp")),
    ("Pause", 0x13, ("pause", "break")),
    ("PrintScreen", 0x2C, ("printscreen", "print", "prtsc")),
    ("Up", 0x26, ("up",)),
    ("Down", 0x28, ("down",)),
    ("Left", 0x25, ("left",)),
    ("Right", 0x27, ("right",)),
]
for _canon, _vk, _aliases in _SPECIAL_HOTKEYS:
    _VK_TO_HOTKEY_NAME[_vk] = _canon
    for _alias in _aliases:
        _HOTKEY_NAME_TO_VK[_alias] = _vk

_PURE_MODIFIER_KEYSYMS = {
    "control_l",
    "control_r",
    "shift_l",
    "shift_r",
    "alt_l",
    "alt_r",
    "meta_l",
    "meta_r",
    "super_l",
    "super_r",
    "win_l",
    "win_r",
}


def parse_hotkey_string(hotkey: str) -> tuple[int, int, str] | None:
    """Converte string de atalho (ex.: 'Ctrl+Shift+V') em (mods, vk, canonical) ou None."""
    if not isinstance(hotkey, str):
        return None
    parts = [p.strip() for p in hotkey.split("+") if p.strip()]
    if not parts:
        return None

    mods = 0
    key_vk: int | None = None
    for part in parts:
        low = part.lower()
        mod_entry = _HOTKEY_MOD_ALIASES.get(low)
        if mod_entry is not None:
            mods |= mod_entry[0]
            continue
        vk = _HOTKEY_NAME_TO_VK.get(low)
        if vk is None or key_vk is not None:
            return None
        key_vk = vk

    if key_vk is None:
        return None
    is_fn_key = 0x70 <= key_vk <= 0x7B
    if mods == 0 and not is_fn_key:
        return None

    canon_parts = [label for bit, label in _HOTKEY_MOD_ORDER if mods & bit]
    canon_parts.append(_VK_TO_HOTKEY_NAME[key_vk])
    return mods, key_vk, "+".join(canon_parts)


def capture_hotkey_from_tk_event(event) -> str | None:
    """Extrai um atalho global canônico de um evento <KeyPress> do Tkinter."""
    keysym = str(getattr(event, "keysym", "") or "")
    if not keysym or keysym.lower() in _PURE_MODIFIER_KEYSYMS:
        return None

    state = int(getattr(event, "state", 0) or 0)
    mods = 0
    if IS_WINDOWS:
        try:
            if _user32.GetKeyState(0x11) < 0:
                mods |= _MOD_CONTROL
            if _user32.GetKeyState(0x12) < 0:
                mods |= _MOD_ALT
            if _user32.GetKeyState(0x10) < 0:
                mods |= _MOD_SHIFT
            if _user32.GetKeyState(0x5B) < 0 or _user32.GetKeyState(0x5C) < 0:
                mods |= _MOD_WIN
        except Exception:
            mods = 0

    if mods == 0:
        if state & 0x0004:
            mods |= _MOD_CONTROL
        if state & 0x0001:
            mods |= _MOD_SHIFT
        if state & 0x20000 or state & 0x0008:
            mods |= _MOD_ALT

    keycode = int(getattr(event, "keycode", 0) or 0)
    key_name = _VK_TO_HOTKEY_NAME.get(keycode) if IS_WINDOWS else None
    if key_name is None:
        low = keysym.lower()
        vk = _HOTKEY_NAME_TO_VK.get(low)
        if vk is not None:
            key_name = _VK_TO_HOTKEY_NAME[vk]
    if not key_name:
        return None

    parts = [label for bit, label in _HOTKEY_MOD_ORDER if mods & bit]
    parts.append(key_name)
    parsed = parse_hotkey_string("+".join(parts))
    return parsed[2] if parsed is not None else None


if IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ole32 = ctypes.WinDLL("ole32", use_last_error=True)

    _WM_DESTROY = 0x0002
    _WM_CLOSE = 0x0010
    _WM_DROPFILES = 0x0233
    _WM_COPYGLOBALDATA = 0x0049
    _WM_HOTKEY = 0x0312
    _WM_LBUTTONUP = 0x0202
    _WM_LBUTTONDBLCLK = 0x0203
    _WM_RBUTTONUP = 0x0205
    _WM_APP = 0x8000
    _WM_TRAYICON = _WM_APP + 1
    _WM_APP_APPLY = _WM_APP + 2
    _GWLP_WNDPROC = -4
    _MSGFLT_ALLOW = 1
    _CF_HDROP = 15
    _GMEM_MOVEABLE = 0x0002
    _GMEM_ZEROINIT = 0x0040

    _NIM_ADD = 0x00000000
    _NIM_MODIFY = 0x00000001
    _NIM_DELETE = 0x00000002
    _NIF_MESSAGE = 0x00000001
    _NIF_ICON = 0x00000002
    _NIF_TIP = 0x00000004
    _IMAGE_ICON = 1
    _LR_LOADFROMFILE = 0x00000010
    _LR_DEFAULTSIZE = 0x00000040
    _IDI_APPLICATION = 32512
    _MF_STRING = 0x00000000
    _MF_SEPARATOR = 0x00000800
    _TPM_LEFTALIGN = 0x0000
    _TPM_RIGHTBUTTON = 0x0002
    _TPM_BOTTOMALIGN = 0x0020
    _TPM_RETURNCMD = 0x0100
    _SW_RESTORE = 9
    _ERROR_HOTKEY_ALREADY_REGISTERED = 1409

    _WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t,
        wintypes.HWND,
        wintypes.UINT,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    )

    class _WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", _WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HCURSOR),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    class _NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256),
            ("uVersion", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64),
            ("dwInfoFlags", wintypes.DWORD),
            ("guidItem", ctypes.c_byte * 16),
            ("hBalloonIcon", wintypes.HICON),
        ]

    _IS_64BIT = ctypes.sizeof(ctypes.c_void_p) == 8
    if _IS_64BIT:
        _get_window_long_ptr = _user32.GetWindowLongPtrW
        _set_window_long_ptr = _user32.SetWindowLongPtrW
    else:
        _get_window_long_ptr = _user32.GetWindowLongW
        _set_window_long_ptr = _user32.SetWindowLongW

    _get_window_long_ptr.argtypes = [wintypes.HWND, ctypes.c_int]
    _get_window_long_ptr.restype = ctypes.c_ssize_t

    _set_window_long_ptr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _set_window_long_ptr.restype = ctypes.c_ssize_t

    _user32.CallWindowProcW.argtypes = [
        ctypes.c_ssize_t,
        wintypes.HWND,
        wintypes.UINT,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    ]
    _user32.CallWindowProcW.restype = ctypes.c_ssize_t

    _user32.DefWindowProcW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    ]
    _user32.DefWindowProcW.restype = ctypes.c_ssize_t

    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetParent.restype = wintypes.HWND

    _user32.ChangeWindowMessageFilterEx.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    _user32.ChangeWindowMessageFilterEx.restype = wintypes.BOOL

    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    _user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
    _user32.RegisterClassExW.restype = wintypes.ATOM

    _user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    _user32.UnregisterClassW.restype = wintypes.BOOL

    _user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    _user32.CreateWindowExW.restype = wintypes.HWND

    _user32.DestroyWindow.argtypes = [wintypes.HWND]
    _user32.DestroyWindow.restype = wintypes.BOOL

    _user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
    ]
    _user32.GetMessageW.restype = ctypes.c_int

    _user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _user32.TranslateMessage.restype = wintypes.BOOL

    _user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _user32.DispatchMessageW.restype = ctypes.c_ssize_t

    _user32.PostMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    ]
    _user32.PostMessageW.restype = wintypes.BOOL

    _user32.PostQuitMessage.argtypes = [ctypes.c_int]
    _user32.PostQuitMessage.restype = None

    _user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    _user32.RegisterWindowMessageW.restype = wintypes.UINT

    _user32.RegisterHotKey.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
    ]
    _user32.RegisterHotKey.restype = wintypes.BOOL

    _user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.UnregisterHotKey.restype = wintypes.BOOL

    _user32.LoadImageW.argtypes = [
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _user32.LoadImageW.restype = wintypes.HANDLE

    _user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    _user32.LoadIconW.restype = wintypes.HICON

    _user32.DestroyIcon.argtypes = [wintypes.HICON]
    _user32.DestroyIcon.restype = wintypes.BOOL

    _user32.CreatePopupMenu.argtypes = []
    _user32.CreatePopupMenu.restype = wintypes.HMENU

    _user32.AppendMenuW.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        ctypes.c_size_t,
        wintypes.LPCWSTR,
    ]
    _user32.AppendMenuW.restype = wintypes.BOOL

    _user32.SetMenuDefaultItem.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
    _user32.SetMenuDefaultItem.restype = wintypes.BOOL

    _user32.TrackPopupMenu.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        ctypes.c_void_p,
    ]
    _user32.TrackPopupMenu.restype = wintypes.BOOL

    _user32.DestroyMenu.argtypes = [wintypes.HMENU]
    _user32.DestroyMenu.restype = wintypes.BOOL

    _user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    _user32.GetCursorPos.restype = wintypes.BOOL

    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.restype = wintypes.BOOL

    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL

    _user32.GetKeyState.argtypes = [ctypes.c_int]
    _user32.GetKeyState.restype = ctypes.c_short

    _shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(_NOTIFYICONDATAW)]
    _shell32.Shell_NotifyIconW.restype = wintypes.BOOL

    _shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    _shell32.DragAcceptFiles.restype = None

    _shell32.DragQueryFileW.argtypes = [
        wintypes.HANDLE,
        wintypes.UINT,
        wintypes.LPWSTR,
        wintypes.UINT,
    ]
    _shell32.DragQueryFileW.restype = wintypes.UINT

    _shell32.DragFinish.argtypes = [wintypes.HANDLE]
    _shell32.DragFinish.restype = None

    _ole32.CoInitialize.argtypes = [ctypes.c_void_p]
    _ole32.CoInitialize.restype = ctypes.c_long

    _ole32.CoUninitialize.argtypes = []
    _ole32.CoUninitialize.restype = None

    _ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    _ole32.CoTaskMemFree.restype = None

    _shell32.SHParseDisplayName.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
    ]
    _shell32.SHParseDisplayName.restype = ctypes.c_long

    _shell32.SHOpenFolderAndSelectItems.argtypes = [
        ctypes.c_void_p,
        wintypes.UINT,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    _shell32.SHOpenFolderAndSelectItems.restype = ctypes.c_long

    _kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    _kernel32.GlobalAlloc.restype = wintypes.HGLOBAL

    _kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalLock.restype = ctypes.c_void_p

    _kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalUnlock.restype = wintypes.BOOL

    _kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalFree.restype = wintypes.HGLOBAL

    _user32.OpenClipboard.argtypes = [wintypes.HWND]
    _user32.OpenClipboard.restype = wintypes.BOOL

    _user32.EmptyClipboard.argtypes = []
    _user32.EmptyClipboard.restype = wintypes.BOOL

    _user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    _user32.SetClipboardData.restype = wintypes.HANDLE

    _user32.CloseClipboard.argtypes = []
    _user32.CloseClipboard.restype = wintypes.BOOL


def bring_tk_window_to_front(root: tk.Tk) -> None:
    """Restaura a janela Tkinter (mesmo se minimizada ou no tray) e traz para frente."""
    try:
        root.deiconify()
        root.state("normal")
        root.lift()
    except tk.TclError:
        return

    if IS_WINDOWS:
        try:
            root.update_idletasks()
            hwnd = 0
            try:
                frame_str = root.wm_frame()
                if frame_str:
                    hwnd = int(frame_str, 16)
            except (ValueError, tk.TclError):
                hwnd = 0
            if not hwnd:
                child_hwnd = root.winfo_id()
                parent_hwnd = _user32.GetParent(child_hwnd)
                hwnd = int(parent_hwnd) if parent_hwnd else int(child_hwnd)
            if hwnd:
                _user32.ShowWindow(hwnd, _SW_RESTORE)
                _user32.SetForegroundWindow(hwnd)
        except Exception:
            pass

    try:
        root.attributes("-topmost", True)
        root.focus_force()
        root.after(180, lambda: _safe_clear_topmost(root))
    except tk.TclError:
        pass


def _safe_clear_topmost(root: tk.Tk) -> None:
    try:
        root.attributes("-topmost", False)
    except tk.TclError:
        pass


class Win32TrayHotkeyService:
    """Ícone de bandeja (System Tray) e atalho global Win32 em thread própria."""

    _HOTKEY_ID = 1
    _TRAY_ICON_ID = 1
    _CMD_SHOW = 1001
    _CMD_PASTE = 1002
    _CMD_QUIT = 1003

    def __init__(
        self,
        root: tk.Tk,
        on_event: Callable[[str], None],
        icon_path: Path = APP_ICON_ICO,
    ) -> None:
        self.root = root
        self.on_event = on_event
        self.icon_path = Path(icon_path)
        self._event_queue: queue.Queue[str] = queue.Queue()
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._hwnd: int = 0
        self._class_name = f"DiscordMediaCensorTray_{id(self)}"
        self._hinstance = None
        self._wndproc_ref = None
        self._hicon = None
        self._owns_hicon = False
        self._taskbar_created_msg = 0
        self._tray_added = False
        self._hotkey_active = False
        self._poll_after_id: str | None = None

        self._desired_tray = False
        self._desired_hk_enabled = False
        self._desired_hk_str = DEFAULT_GLOBAL_HOTKEY
        self._desired_hk_paused = False
        self._hotkey_registered = False
        self._hotkey_error = ""

        self._ready_event = threading.Event()
        self._apply_event = threading.Event()

    def start(
        self,
        tray_enabled: bool,
        hotkey_enabled: bool,
        hotkey_str: str,
    ) -> tuple[bool, str]:
        if not IS_WINDOWS:
            return False, "Disponível apenas no Windows."
        if self._running:
            return self.configure(tray_enabled, hotkey_enabled, hotkey_str)

        with self._lock:
            self._desired_tray = bool(tray_enabled)
            self._desired_hk_enabled = bool(hotkey_enabled)
            self._desired_hk_str = hotkey_str or DEFAULT_GLOBAL_HOTKEY
            self._desired_hk_paused = False
            self._hotkey_registered = False
            self._hotkey_error = ""

        self._ready_event.clear()
        self._running = True
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()
        self._ready_event.wait(timeout=2.0)
        self._poll_events()
        with self._lock:
            return self._hotkey_registered, self._hotkey_error

    def configure(
        self,
        tray_enabled: bool,
        hotkey_enabled: bool,
        hotkey_str: str,
        hotkey_paused: bool = False,
    ) -> tuple[bool, str]:
        if not IS_WINDOWS:
            return False, "Disponível apenas no Windows."
        with self._lock:
            self._desired_tray = bool(tray_enabled)
            self._desired_hk_enabled = bool(hotkey_enabled)
            self._desired_hk_str = hotkey_str or DEFAULT_GLOBAL_HOTKEY
            self._desired_hk_paused = bool(hotkey_paused)
            hwnd = self._hwnd

        if not self._running or not hwnd:
            with self._lock:
                return self._hotkey_registered, self._hotkey_error

        self._apply_event.clear()
        _user32.PostMessageW(hwnd, _WM_APP_APPLY, 0, 0)
        self._apply_event.wait(timeout=1.0)
        with self._lock:
            return self._hotkey_registered, self._hotkey_error

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._poll_after_id is not None:
            try:
                self.root.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None

        hwnd = self._hwnd
        if hwnd and IS_WINDOWS:
            try:
                _user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0)
            except Exception:
                pass

        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

        if IS_WINDOWS and self._hinstance:
            try:
                _user32.UnregisterClassW(self._class_name, self._hinstance)
            except Exception:
                pass
        self._hwnd = 0
        self._wndproc_ref = None

    def _poll_events(self) -> None:
        if not self._running:
            return
        try:
            while True:
                action = self._event_queue.get_nowait()
                self.on_event(action)
        except queue.Empty:
            pass
        if self._running:
            try:
                self._poll_after_id = self.root.after(60, self._poll_events)
            except tk.TclError:
                self._poll_after_id = None

    def _load_tray_icon(self):
        if self.icon_path.is_file():
            hicon = _user32.LoadImageW(
                None,
                str(self.icon_path),
                _IMAGE_ICON,
                0,
                0,
                _LR_LOADFROMFILE | _LR_DEFAULTSIZE,
            )
            if hicon:
                return hicon, True
        return _user32.LoadIconW(None, ctypes.c_void_p(_IDI_APPLICATION)), False

    def _build_nid(self, hwnd: int, tooltip: str) -> _NOTIFYICONDATAW:
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = self._TRAY_ICON_ID
        nid.uFlags = _NIF_MESSAGE | _NIF_ICON | _NIF_TIP
        nid.uCallbackMessage = _WM_TRAYICON
        nid.hIcon = self._hicon
        nid.szTip = tooltip[:127]
        return nid

    def _make_tooltip(self, hk_enabled: bool, hk_str: str, hk_ok: bool) -> str:
        if hk_enabled and hk_ok and hk_str:
            return f"Discord Media Censor ({hk_str})"
        return "Discord Media Censor"

    def _update_tray_on_thread(self, hwnd: int, tray_enabled: bool, tooltip: str) -> None:
        if tray_enabled:
            nid = self._build_nid(hwnd, tooltip)
            if not self._tray_added:
                if _shell32.Shell_NotifyIconW(_NIM_ADD, ctypes.byref(nid)):
                    self._tray_added = True
            else:
                if not _shell32.Shell_NotifyIconW(_NIM_MODIFY, ctypes.byref(nid)):
                    self._tray_added = bool(_shell32.Shell_NotifyIconW(_NIM_ADD, ctypes.byref(nid)))
        elif self._tray_added:
            nid = _NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
            nid.hWnd = hwnd
            nid.uID = self._TRAY_ICON_ID
            _shell32.Shell_NotifyIconW(_NIM_DELETE, ctypes.byref(nid))
            self._tray_added = False

    def _apply_state_on_thread(self, hwnd: int) -> None:
        with self._lock:
            tray_enabled = self._desired_tray
            hk_enabled = self._desired_hk_enabled
            hk_str = self._desired_hk_str
            hk_paused = self._desired_hk_paused

        if self._hotkey_active:
            _user32.UnregisterHotKey(hwnd, self._HOTKEY_ID)
            self._hotkey_active = False

        registered = False
        error_msg = ""
        if hk_enabled and not hk_paused:
            parsed = parse_hotkey_string(hk_str)
            if parsed is None:
                error_msg = "Atalho inválido."
            else:
                mods, vk, canon = parsed
                ctypes.set_last_error(0)
                if _user32.RegisterHotKey(hwnd, self._HOTKEY_ID, mods | _MOD_NOREPEAT, vk):
                    self._hotkey_active = True
                    registered = True
                    hk_str = canon
                else:
                    err_code = ctypes.get_last_error()
                    if err_code == _ERROR_HOTKEY_ALREADY_REGISTERED:
                        error_msg = "Atalho já está em uso por outro aplicativo."
                    else:
                        error_msg = f"Falha ao registrar atalho (erro {err_code})."

        tooltip = self._make_tooltip(hk_enabled, hk_str, registered)
        self._update_tray_on_thread(hwnd, tray_enabled, tooltip)

        with self._lock:
            self._hotkey_registered = registered
            self._hotkey_error = error_msg

    def _show_context_menu(self, hwnd: int) -> None:
        with self._lock:
            hk_enabled = self._desired_hk_enabled
            hk_str = self._desired_hk_str
            hk_ok = self._hotkey_registered

        paste_label = (
            f"Abrir e colar mídia ({hk_str})"
            if hk_enabled and hk_ok and hk_str
            else "Abrir e colar mídia"
        )
        hmenu = _user32.CreatePopupMenu()
        if not hmenu:
            return
        try:
            _user32.AppendMenuW(hmenu, _MF_STRING, self._CMD_SHOW, "Abrir Discord Media Censor")
            _user32.AppendMenuW(hmenu, _MF_STRING, self._CMD_PASTE, paste_label)
            _user32.AppendMenuW(hmenu, _MF_SEPARATOR, 0, None)
            _user32.AppendMenuW(hmenu, _MF_STRING, self._CMD_QUIT, "Sair")
            _user32.SetMenuDefaultItem(hmenu, self._CMD_SHOW, 0)

            pt = wintypes.POINT()
            _user32.GetCursorPos(ctypes.byref(pt))
            _user32.SetForegroundWindow(hwnd)
            cmd = _user32.TrackPopupMenu(
                hmenu,
                _TPM_LEFTALIGN | _TPM_BOTTOMALIGN | _TPM_RETURNCMD | _TPM_RIGHTBUTTON,
                pt.x,
                pt.y,
                0,
                hwnd,
                None,
            )
            _user32.PostMessageW(hwnd, 0, 0, 0)
            if cmd == self._CMD_SHOW:
                self._event_queue.put("show")
            elif cmd == self._CMD_PASTE:
                self._event_queue.put("hotkey_paste")
            elif cmd == self._CMD_QUIT:
                self._event_queue.put("quit")
        finally:
            _user32.DestroyMenu(hmenu)

    def _thread_main(self) -> None:
        self._hinstance = _kernel32.GetModuleHandleW(None)
        self._taskbar_created_msg = _user32.RegisterWindowMessageW("TaskbarCreated")
        self._hicon, self._owns_hicon = self._load_tray_icon()

        def _wndproc(hwnd, msg, wparam, lparam):
            try:
                if msg == _WM_HOTKEY and wparam == self._HOTKEY_ID:
                    self._event_queue.put("hotkey_paste")
                    return 0
                if msg == _WM_TRAYICON:
                    if lparam in (_WM_LBUTTONUP, _WM_LBUTTONDBLCLK):
                        self._event_queue.put("show")
                        return 0
                    if lparam == _WM_RBUTTONUP:
                        self._show_context_menu(hwnd)
                        return 0
                if msg == _WM_APP_APPLY:
                    self._apply_state_on_thread(hwnd)
                    self._apply_event.set()
                    return 0
                if self._taskbar_created_msg and msg == self._taskbar_created_msg:
                    with self._lock:
                        tray_enabled = self._desired_tray
                        hk_enabled = self._desired_hk_enabled
                        hk_str = self._desired_hk_str
                        hk_ok = self._hotkey_registered
                    if tray_enabled:
                        self._tray_added = False
                        self._update_tray_on_thread(
                            hwnd,
                            True,
                            self._make_tooltip(hk_enabled, hk_str, hk_ok),
                        )
                    return 0
                if msg == _WM_CLOSE:
                    _user32.DestroyWindow(hwnd)
                    return 0
                if msg == _WM_DESTROY:
                    if self._hotkey_active:
                        _user32.UnregisterHotKey(hwnd, self._HOTKEY_ID)
                        self._hotkey_active = False
                    if self._tray_added:
                        nid = _NOTIFYICONDATAW()
                        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
                        nid.hWnd = hwnd
                        nid.uID = self._TRAY_ICON_ID
                        _shell32.Shell_NotifyIconW(_NIM_DELETE, ctypes.byref(nid))
                        self._tray_added = False
                    if self._owns_hicon and self._hicon:
                        _user32.DestroyIcon(self._hicon)
                        self._hicon = None
                        self._owns_hicon = False
                    _user32.PostQuitMessage(0)
                    return 0
            except Exception:
                pass
            return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = _WNDPROC(_wndproc)

        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = self._hinstance
        wc.hIcon = self._hicon
        wc.hIconSm = self._hicon
        wc.lpszClassName = self._class_name

        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            with self._lock:
                self._hotkey_error = "Falha ao inicializar serviço de bandeja."
            self._ready_event.set()
            return

        # Janela top-level invisível (NÃO HWND_MESSAGE) para receber TaskbarCreated
        hwnd = _user32.CreateWindowExW(
            0,
            self._class_name,
            "DiscordMediaCensorTray",
            0,
            0,
            0,
            0,
            0,
            None,
            None,
            self._hinstance,
            None,
        )
        if not hwnd:
            with self._lock:
                self._hotkey_error = "Falha ao criar janela de bandeja."
            self._ready_event.set()
            return

        self._hwnd = int(hwnd)
        self._apply_state_on_thread(self._hwnd)
        self._ready_event.set()

        msg = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(msg))
            _user32.DispatchMessageW(ctypes.byref(msg))


class Win32DropTarget:
    """Subclasseia o HWND principal do Tk via ctypes para receber WM_DROPFILES (Unicode)."""

    def __init__(self, root: tk.Tk, on_drop: Callable[[list[str]], None]) -> None:
        self.root = root
        self.on_drop = on_drop
        self.hwnd: int = 0
        self._old_wndproc: int = 0
        self._new_wndproc = None
        self._attached = False
        self._drop_queue: queue.Queue[list[str]] = queue.Queue()
        self._poll_after_id: str | None = None

    def attach(self) -> bool:
        if not IS_WINDOWS or self._attached:
            return False

        self.root.update_idletasks()
        hwnd = 0
        try:
            frame_str = self.root.wm_frame()
            if frame_str:
                hwnd = int(frame_str, 16)
        except (ValueError, tk.TclError):
            hwnd = 0

        if not hwnd:
            child_hwnd = self.root.winfo_id()
            parent_hwnd = _user32.GetParent(child_hwnd)
            hwnd = int(parent_hwnd) if parent_hwnd else int(child_hwnd)

        if not hwnd:
            return False

        self.hwnd = hwnd

        # Permite drag & drop mesmo se a integridade do processo diferir (ex.: admin/normal)
        try:
            _user32.ChangeWindowMessageFilterEx(self.hwnd, _WM_DROPFILES, _MSGFLT_ALLOW, None)
            _user32.ChangeWindowMessageFilterEx(self.hwnd, _WM_COPYGLOBALDATA, _MSGFLT_ALLOW, None)
        except OSError:
            pass

        _shell32.DragAcceptFiles(self.hwnd, True)

        def _wndproc_callback(h_wnd, msg, wparam, lparam):
            if msg == _WM_DROPFILES:
                try:
                    paths = self._extract_dropped_paths(wparam)
                    if paths:
                        self._drop_queue.put(paths)
                except Exception:
                    pass
                return 0
            return _user32.CallWindowProcW(self._old_wndproc, h_wnd, msg, wparam, lparam)

        self._new_wndproc = _WNDPROC(_wndproc_callback)
        new_ptr = ctypes.cast(self._new_wndproc, ctypes.c_void_p).value
        if not new_ptr:
            self._new_wndproc = None
            return False

        old_ptr = _get_window_long_ptr(self.hwnd, _GWLP_WNDPROC)
        if not old_ptr:
            self._new_wndproc = None
            return False

        self._old_wndproc = old_ptr
        _set_window_long_ptr(self.hwnd, _GWLP_WNDPROC, new_ptr)
        self._attached = True
        self._poll_drops()
        return True

    def _poll_drops(self) -> None:
        if not self._attached:
            return
        try:
            while True:
                paths = self._drop_queue.get_nowait()
                self.on_drop(paths)
        except queue.Empty:
            pass
        if self._attached:
            try:
                self._poll_after_id = self.root.after(60, self._poll_drops)
            except tk.TclError:
                self._poll_after_id = None

    @staticmethod
    def _extract_dropped_paths(wparam: int) -> list[str]:
        hdrop = wintypes.HANDLE(wparam)
        paths: list[str] = []
        try:
            count = _shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
            for idx in range(count):
                length = _shell32.DragQueryFileW(hdrop, idx, None, 0)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    _shell32.DragQueryFileW(hdrop, idx, buf, length + 1)
                    paths.append(buf.value)
        finally:
            _shell32.DragFinish(hdrop)
        return paths

    def detach(self) -> None:
        if not IS_WINDOWS or not self._attached:
            return
        self._attached = False
        if self._poll_after_id is not None:
            try:
                self.root.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
        try:
            if self.hwnd and self._old_wndproc:
                _set_window_long_ptr(self.hwnd, _GWLP_WNDPROC, self._old_wndproc)
                _shell32.DragAcceptFiles(self.hwnd, False)
        except OSError:
            pass
        finally:
            self._old_wndproc = 0
            self._new_wndproc = None


def copy_files_to_clipboard(paths: list[Path]) -> None:
    """Copia arquivos para a área de transferência do Windows via CF_HDROP (Unicode)."""
    if not IS_WINDOWS:
        raise RuntimeError("Copiar arquivos para o clipboard só é suportado no Windows.")
    if not paths:
        raise ValueError("Nenhum arquivo para copiar.")

    # DROPFILES struct: pFiles(20), pt.x(0), pt.y(0), fNC(0), fWide(1)
    header = struct.pack("<5I", 20, 0, 0, 0, 1)
    joined = "\0".join(str(p.resolve()) for p in paths) + "\0\0"
    payload = header + joined.encode("utf-16le")

    hglobal = _kernel32.GlobalAlloc(_GMEM_MOVEABLE | _GMEM_ZEROINIT, len(payload))
    if not hglobal:
        raise RuntimeError("Falha ao alocar memória para o clipboard.")

    ptr = _kernel32.GlobalLock(hglobal)
    if not ptr:
        _kernel32.GlobalFree(hglobal)
        raise RuntimeError("Falha ao travar memória do clipboard.")

    try:
        ctypes.memmove(ptr, payload, len(payload))
    finally:
        _kernel32.GlobalUnlock(hglobal)

    opened = False
    for _ in range(5):
        if _user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.04)

    if not opened:
        _kernel32.GlobalFree(hglobal)
        raise RuntimeError("Não foi possível abrir a área de transferência do Windows.")

    try:
        if not _user32.EmptyClipboard():
            _kernel32.GlobalFree(hglobal)
            raise RuntimeError("Falha ao limpar a área de transferência.")
        if not _user32.SetClipboardData(_CF_HDROP, hglobal):
            _kernel32.GlobalFree(hglobal)
            raise RuntimeError("Falha ao enviar os arquivos para o clipboard.")
        # Após sucesso em SetClipboardData, o Windows assume a posse de hglobal.
    finally:
        _user32.CloseClipboard()


def reveal_file_in_explorer(target: Path) -> None:
    """Abre a pasta do arquivo no Explorer com o item selecionado (suporta espaços e Unicode)."""
    resolved = target.resolve()
    norm_path = os.path.normpath(str(resolved))
    if not IS_WINDOWS:
        os.startfile(str(resolved.parent))  # type: ignore[attr-defined]
        return

    co_inited = False
    pidl = ctypes.c_void_p()
    try:
        hr_co = _ole32.CoInitialize(None)
        co_inited = hr_co in (0, 1)
        hr_parse = _shell32.SHParseDisplayName(
            norm_path,
            None,
            ctypes.byref(pidl),
            0,
            None,
        )
        if hr_parse >= 0 and pidl.value:
            hr_open = _shell32.SHOpenFolderAndSelectItems(pidl, 0, None, 0)
            if hr_open >= 0:
                return
    except (OSError, AttributeError, ValueError):
        pass
    finally:
        if pidl.value:
            _ole32.CoTaskMemFree(pidl)
        if co_inited:
            _ole32.CoUninitialize()

    try:
        subprocess.Popen(["explorer", "/select,", norm_path])
        return
    except OSError:
        pass

    os.startfile(str(resolved.parent))


# =============================================================================
# 4. Interface Gráfica Desktop (Tkinter com tema escuro estilo Discord)
# =============================================================================


@dataclass
class QueueItem:
    display_name: str
    path: Path | None = None
    image: Image.Image | None = None
    base_stem: str = "imagem"
    dimensions: tuple[int, int] | None = None
    thumb_photo: ImageTk.PhotoImage | None = None
    is_video: bool = False
    video_duration: float | None = None
    preview_frame: Image.Image | None = None


def build_queue_thumbnail(
    source: Path | str | Image.Image,
    size: int = 44,
    is_video: bool = False,
) -> tuple[ImageTk.PhotoImage, tuple[int, int] | None]:
    """Cria miniatura quadrada (PhotoImage) e retorna também as dimensões originais."""
    dims: tuple[int, int] | None = None
    try:
        if isinstance(source, (str, Path)):
            with Image.open(source) as raw:
                if getattr(raw, "is_animated", False):
                    raw.seek(0)
                img = ImageOps.exif_transpose(raw).copy()
        else:
            img = source.copy()

        dims = img.size
        if _has_transparency(img):
            rgba = img.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (*COVER_BG_RGB, 255))
            img = Image.alpha_composite(bg, rgba).convert("RGB")
        else:
            img = img.convert("RGB")

        tile = ImageOps.fit(img, (size, size), method=Image.Resampling.LANCZOS)
    except Exception:
        tile = Image.new("RGB", (size, size), (36, 38, 44))
        tdraw = ImageDraw.Draw(tile)
        if not is_video:
            tdraw.line((10, 10, size - 11, size - 11), fill=(95, 98, 108), width=2)
            tdraw.line((size - 11, 10, 10, size - 11), fill=(95, 98, 108), width=2)

    if is_video:
        badge_s = max(14, int(size * 0.36))
        scale = 2
        patch = Image.new("RGBA", (badge_s * scale, badge_s * scale), (0, 0, 0, 0))
        pdraw = ImageDraw.Draw(patch)
        pdraw.rounded_rectangle(
            (0, 0, badge_s * scale - 1, badge_s * scale - 1),
            radius=max(4, (badge_s * scale) // 3),
            fill=(0, 0, 0, 210),
            outline=(255, 255, 255, 110),
            width=scale,
        )
        tri_h = badge_s * scale * 0.52
        tri_w = tri_h * 0.85
        cx = badge_s * scale / 2 + badge_s * scale * 0.05
        cy = badge_s * scale / 2
        pdraw.polygon(
            [(cx - tri_w / 2, cy - tri_h / 2), (cx - tri_w / 2, cy + tri_h / 2), (cx + tri_w / 2, cy)],
            fill=(255, 255, 255, 240),
        )
        badge = patch.resize((badge_s, badge_s), Image.Resampling.LANCZOS)
        tile_rgba = tile.convert("RGBA")
        tile_rgba.paste(badge, (size - badge_s - 2, size - badge_s - 2), badge)
        tile = tile_rgba.convert("RGB")

    draw = ImageDraw.Draw(tile)
    draw.rectangle((0, 0, size - 1, size - 1), outline="#3a3d45", width=1)
    return ImageTk.PhotoImage(tile), dims


def _format_size_kb(size_bytes: int) -> str:
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.2f} MB"
    return f"{max(1, size_bytes // 1024)} KB"


class CensorApp:
    def __init__(
        self,
        root: tk.Tk,
        initial_files: list[str] | None = None,
        config_path: Path | None = None,
        app_output_dir: Path | None = None,
        enable_system_hooks: bool = True,
    ) -> None:
        self.root = root
        self.root.title("Discord Media Censor")
        self.root.geometry("1020x805")
        self.root.minsize(880, 755)
        self.root.configure(bg=UI_BG)
        self._app_icon_photo: ImageTk.PhotoImage | None = None
        self._apply_window_icon()

        self.config_path = Path(config_path) if config_path is not None else CONFIG_PATH
        self.app_output_dir = Path(app_output_dir) if app_output_dir is not None else APP_OUTPUT_DIR
        cfg = load_config(self.config_path)
        self.generated_files: list[dict] = normalize_generated_files(cfg.get("generated_files"))

        self.queue: list[QueueItem] = []
        self.selected_index: int | None = None
        self._queue_rows: list[dict] = []
        self.last_outputs: list[Path] = []
        self.is_generating = False
        self._preview_after_id: str | None = None
        self._save_after_id: str | None = None
        self._preview_photo: ImageTk.PhotoImage | None = None
        self._cached_preview_key: tuple | None = None
        self._cached_content_img: Image.Image | None = None
        self._cached_bar_h: int = 0
        self._clipboard_counter = 0
        self._mode_buttons: dict[str, tk.Button] = {}

        # Estado de bandeja do sistema, atalho global e popups
        self._enable_system_hooks = bool(enable_system_hooks)
        self._hidden_to_tray = False
        self._is_quitting = False
        self._hotkey_registered = False
        self._hotkey_error = ""
        self._hotkey_paste_dialog_open = False
        self._settings_dialog: tk.Toplevel | None = None
        self.tray_service: Win32TrayHotkeyService | None = None

        # Histórico de frases por modo + estado do popup de autocomplete
        self.comment_history: dict[str, list[str]] = normalize_comment_history(cfg.get("comment_history"))
        self._history_popup: tk.Toplevel | None = None
        self._history_popup_items: list[str] = []
        self._history_popup_rows: list[tuple[tk.Frame, tk.Label, tk.Button]] = []
        self._history_popup_index: int = -1
        self._history_popup_manual: bool = False
        self._suppress_autocomplete: bool = False

        # Variáveis de configuração (restauradas de config.json)
        self.mode_var = tk.StringVar(value=cfg["mode"])
        self.title_var = tk.StringVar(value=cfg["title"])
        self.comment_font_auto_var = tk.BooleanVar(value=cfg["comment_font_auto"])
        self.comment_font_size_var = tk.StringVar(value=cfg["comment_font_size"])
        self.cover_dur_var = tk.StringVar(value=cfg["cover_duration"])
        self.image_dur_var = tk.StringVar(value=cfg["image_duration"])
        self.blur_bg_var = tk.BooleanVar(value=cfg["blur_bg"])
        self.bottom_bar_var = tk.BooleanVar(value=cfg["bottom_bar"])
        self.bottom_bar_color_var = tk.StringVar(value=cfg["bottom_bar_color"])
        self.bottom_bar_text_var = tk.StringVar(value=cfg["bottom_bar_text"])
        self.auto_cleanup_var = tk.BooleanVar(value=cfg["auto_cleanup"])
        self.cleanup_days_var = tk.StringVar(value=cfg["cleanup_max_days"])
        self.cleanup_max_files_var = tk.StringVar(value=cfg["cleanup_max_files"])
        self.same_folder_var = tk.BooleanVar(value=cfg["same_folder"])
        self.output_dir_var = tk.StringVar(value=cfg["output_dir"])
        self.minimize_to_tray_var = tk.BooleanVar(value=cfg["minimize_to_tray"])
        self.global_hotkey_enabled_var = tk.BooleanVar(value=cfg["global_hotkey_enabled"])
        self.global_hotkey_var = tk.StringVar(value=cfg["global_hotkey"])
        self.auto_clear_on_copy_var = tk.BooleanVar(value=cfg["auto_clear_on_copy"])
        self.status_var = tk.StringVar(
            value="Arraste imagens ou vídeos aqui, clique para selecionar ou pressione Ctrl+V."
        )
        self.preview_info_var = tk.StringVar(value="Exemplo 1280×720 • 3,5s total")

        self._build_ui()
        self._bind_events()

        # Instala hook nativo Win32 Unicode WM_DROPFILES
        self.drop_target = Win32DropTarget(self.root, self.add_paths)
        if self._enable_system_hooks:
            self.drop_target.attach()

        # Inicia serviço nativo de bandeja (tray) e atalho global
        if IS_WINDOWS and self._enable_system_hooks:
            self.tray_service = Win32TrayHotkeyService(self.root, self._on_tray_service_event)
            self._hotkey_registered, self._hotkey_error = self.tray_service.start(
                tray_enabled=self.minimize_to_tray_var.get(),
                hotkey_enabled=self.global_hotkey_enabled_var.get(),
                hotkey_str=self.global_hotkey_var.get(),
            )
        self._update_settings_button()

        if initial_files:
            self.add_paths(initial_files)
        else:
            self._refresh_queue_ui(select_last=False)

        # Limpeza automática inicial (apenas arquivos gerados pelo app / pasta ./output)
        self.generated_files = discover_legacy_output_files(self.generated_files, self.app_output_dir)
        if self.auto_cleanup_var.get():
            self.run_cleanup(quiet=True)

    # -------------------------------------------------------------------------
    # Construção da UI
    # -------------------------------------------------------------------------

    def _apply_window_icon(self) -> None:
        if IS_WINDOWS and APP_ICON_ICO.is_file():
            try:
                self.root.iconbitmap(default=str(APP_ICON_ICO))
                return
            except tk.TclError:
                pass
        if APP_ICON_PNG.is_file():
            try:
                with Image.open(APP_ICON_PNG) as raw:
                    self._app_icon_photo = ImageTk.PhotoImage(raw.convert("RGBA"))
                self.root.iconphoto(True, self._app_icon_photo)
            except (OSError, tk.TclError):
                pass

    def _build_ui(self) -> None:
        container = tk.Frame(self.root, bg=UI_BG, padx=16, pady=10)
        container.pack(fill=tk.BOTH, expand=True)
        container.columnconfigure(0, weight=5, minsize=410)
        container.columnconfigure(1, weight=6, minsize=360)
        container.rowconfigure(0, weight=1)

        # ----- Coluna esquerda (entrada & configurações) -----
        left = tk.Frame(container, bg=UI_BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        left.columnconfigure(0, weight=1)

        header_frame = tk.Frame(left, bg=UI_BG)
        header_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        header_top = tk.Frame(header_frame, bg=UI_BG)
        header_top.pack(fill=tk.X)
        tk.Label(
            header_top,
            text="Discord Media Censor",
            bg=UI_BG,
            fg=UI_TEXT,
            font=("Segoe UI", 15, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT)
        self.tray_btn = tk.Button(
            header_top,
            text="▾ Tray",
            command=self._hide_to_tray,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=3,
            font=("Segoe UI", 8),
            cursor="hand2",
        )
        self.tray_btn.pack(side=tk.RIGHT, padx=(6, 0))
        self.settings_btn = tk.Button(
            header_top,
            text=f"⚙ {self.global_hotkey_var.get()}",
            command=self.open_tray_hotkey_dialog,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=3,
            font=("Segoe UI", 8),
            cursor="hand2",
        )
        self.settings_btn.pack(side=tk.RIGHT)
        tk.Label(
            header_frame,
            text="MP4 curto com capa +18, +16, +14, Sensível ou Spoiler e info do conteúdo.",
            bg=UI_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill=tk.X)

        # Zona de arrastar e soltar
        drop_outer = tk.Frame(
            left,
            bg=UI_DROP_BORDER,
            padx=1,
            pady=1,
            cursor="hand2",
        )
        drop_outer.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.drop_zone = tk.Frame(
            drop_outer,
            bg=UI_DROP_BG,
            padx=14,
            pady=10,
            cursor="hand2",
        )
        self.drop_zone.pack(fill=tk.BOTH, expand=True)
        self.drop_title_lbl = tk.Label(
            self.drop_zone,
            text="Arraste imagens ou vídeos aqui",
            bg=UI_DROP_BG,
            fg=UI_TEXT,
            font=("Segoe UI", 11, "bold"),
            cursor="hand2",
        )
        self.drop_title_lbl.pack()
        self.drop_sub_lbl = tk.Label(
            self.drop_zone,
            text="PNG/JPG/WEBP/GIF ou MP4/MOV/WEBM/MKV • Ctrl+V para colar",
            bg=UI_DROP_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 8),
            cursor="hand2",
        )
        self.drop_sub_lbl.pack(pady=(3, 0))

        for widget in (drop_outer, self.drop_zone, self.drop_title_lbl, self.drop_sub_lbl):
            widget.bind("<Button-1>", lambda _e: self.select_files())

        # Fila de mídia
        queue_header = tk.Frame(left, bg=UI_BG)
        queue_header.grid(row=2, column=0, sticky="ew", pady=(0, 4))
        self.queue_label = tk.Label(
            queue_header,
            text="Fila de mídia (0)",
            bg=UI_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 9, "bold"),
        )
        self.queue_label.pack(side=tk.LEFT)

        tk.Button(
            queue_header,
            text="Limpar",
            command=self.clear_queue,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=2,
            font=("Segoe UI", 8),
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=(6, 0))
        tk.Button(
            queue_header,
            text="Remover",
            command=self.remove_selected,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=2,
            font=("Segoe UI", 8),
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        list_wrap = tk.Frame(left, bg=UI_BORDER, padx=1, pady=1)
        list_wrap.grid(row=3, column=0, sticky="nsew", pady=(0, 8))
        left.rowconfigure(3, weight=1, minsize=104)

        scrollbar = tk.Scrollbar(list_wrap, orient=tk.VERTICAL)
        self.queue_canvas = tk.Canvas(
            list_wrap,
            bg=UI_INPUT,
            highlightthickness=0,
            bd=0,
            height=104,
            yscrollcommand=scrollbar.set,
        )
        scrollbar.config(command=self.queue_canvas.yview)
        self.queue_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.queue_inner = tk.Frame(self.queue_canvas, bg=UI_INPUT)
        self._queue_inner_window = self.queue_canvas.create_window(
            (0, 0),
            window=self.queue_inner,
            anchor="nw",
        )
        self.queue_inner.bind(
            "<Configure>",
            lambda _e: self.queue_canvas.configure(scrollregion=self.queue_canvas.bbox("all")),
        )
        self.queue_canvas.bind(
            "<Configure>",
            lambda e: self.queue_canvas.itemconfigure(self._queue_inner_window, width=e.width),
        )
        self.queue_canvas.bind("<MouseWheel>", self._on_queue_mousewheel)
        self.queue_inner.bind("<MouseWheel>", self._on_queue_mousewheel)

        # Seletor de modo (classificação da capa)
        mode_frame = tk.Frame(left, bg=UI_BG)
        mode_frame.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        tk.Label(
            mode_frame,
            text="Modo da capa",
            bg=UI_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 3))
        mode_btn_row = tk.Frame(mode_frame, bg=UI_BG)
        mode_btn_row.pack(fill=tk.X)
        mode_keys = list(COVER_MODES.keys())
        for idx, mkey in enumerate(mode_keys):
            mcfg = COVER_MODES[mkey]
            mode_btn_row.columnconfigure(idx, weight=1)
            btn = tk.Button(
                mode_btn_row,
                text=mcfg.button_label,
                command=lambda k=mkey: self.set_mode(k),
                bg=UI_BTN,
                fg=UI_TEXT,
                activebackground=mcfg.accent_hex,
                activeforeground=mcfg.badge_fg_hex,
                relief=tk.FLAT,
                bd=0,
                padx=4,
                pady=5,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
            )
            pad_r = 4 if idx < len(mode_keys) - 1 else 0
            btn.grid(row=0, column=idx, sticky="ew", padx=(0, pad_r))
            self._mode_buttons[mkey] = btn
        self._update_mode_buttons()

        # Título da capa
        tk.Label(
            left,
            text="Título da capa",
            bg=UI_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).grid(row=5, column=0, sticky="ew", pady=(0, 3))
        self.title_entry = tk.Entry(
            left,
            textvariable=self.title_var,
            bg=UI_INPUT,
            fg=UI_TEXT,
            insertbackground=UI_TEXT,
            relief=tk.FLAT,
            bd=6,
            highlightthickness=1,
            highlightbackground=UI_BORDER,
            highlightcolor=UI_PRIMARY,
            font=("Segoe UI", 10),
        )
        self.title_entry.grid(row=6, column=0, sticky="ew", pady=(0, 8))

        # Comentário opcional + frases salvas + controle de tamanho da fonte
        comment_head = tk.Frame(left, bg=UI_BG)
        comment_head.grid(row=7, column=0, sticky="ew", pady=(0, 3))
        tk.Label(
            comment_head,
            text="Comentário / Info",
            bg=UI_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT)

        self.comment_font_spin = tk.Spinbox(
            comment_head,
            from_=16,
            to=120,
            increment=2,
            width=4,
            textvariable=self.comment_font_size_var,
            bg=UI_INPUT,
            fg=UI_TEXT,
            disabledbackground=UI_SURFACE,
            disabledforeground="#7c8089",
            insertbackground=UI_TEXT,
            buttonbackground=UI_BTN,
            relief=tk.FLAT,
            bd=3,
            font=("Segoe UI", 8),
        )
        self.comment_font_spin.pack(side=tk.RIGHT)
        tk.Label(
            comment_head,
            text="Tam:",
            bg=UI_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 8),
        ).pack(side=tk.RIGHT, padx=(6, 3))
        self.comment_font_auto_check = tk.Checkbutton(
            comment_head,
            text="Auto",
            variable=self.comment_font_auto_var,
            bg=UI_BG,
            fg=UI_TEXT,
            selectcolor=UI_INPUT,
            activebackground=UI_BG,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 8),
            cursor="hand2",
            command=self._update_comment_font_state,
        )
        self.comment_font_auto_check.pack(side=tk.RIGHT)
        self.history_btn = tk.Button(
            comment_head,
            text="Frases ▾",
            command=self.toggle_history_popup,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=7,
            pady=2,
            font=("Segoe UI", 8),
            cursor="hand2",
        )
        self.history_btn.pack(side=tk.RIGHT, padx=(0, 6))
        self._update_comment_font_state()

        text_wrap = tk.Frame(left, bg=UI_BORDER, padx=1, pady=1)
        text_wrap.grid(row=8, column=0, sticky="ew", pady=(0, 8))
        self.comment_text = tk.Text(
            text_wrap,
            width=36,
            height=3,
            wrap=tk.WORD,
            bg=UI_INPUT,
            fg=UI_TEXT,
            insertbackground=UI_TEXT,
            relief=tk.FLAT,
            bd=6,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        self.comment_text.pack(fill=tk.BOTH, expand=True)

        # Opções compactas (2 linhas)
        opts = tk.Frame(left, bg=UI_SURFACE, padx=10, pady=6)
        opts.grid(row=9, column=0, sticky="ew", pady=(0, 8))

        opts_row1 = tk.Frame(opts, bg=UI_SURFACE)
        opts_row1.pack(fill=tk.X)

        tk.Label(opts_row1, text="Capa (s):", bg=UI_SURFACE, fg=UI_MUTED, font=("Segoe UI", 9)).pack(
            side=tk.LEFT
        )
        self.cover_dur_spin = tk.Spinbox(
            opts_row1,
            from_=0.1,
            to=5.0,
            increment=0.1,
            width=4,
            textvariable=self.cover_dur_var,
            bg=UI_INPUT,
            fg=UI_TEXT,
            insertbackground=UI_TEXT,
            buttonbackground=UI_BTN,
            relief=tk.FLAT,
            bd=4,
            font=("Segoe UI", 9),
        )
        self.cover_dur_spin.pack(side=tk.LEFT, padx=(4, 10))

        tk.Label(opts_row1, text="Imagem (s):", bg=UI_SURFACE, fg=UI_MUTED, font=("Segoe UI", 9)).pack(
            side=tk.LEFT
        )
        self.image_dur_spin = tk.Spinbox(
            opts_row1,
            from_=0.5,
            to=30.0,
            increment=0.5,
            width=4,
            textvariable=self.image_dur_var,
            bg=UI_INPUT,
            fg=UI_TEXT,
            insertbackground=UI_TEXT,
            buttonbackground=UI_BTN,
            relief=tk.FLAT,
            bd=4,
            font=("Segoe UI", 9),
        )
        self.image_dur_spin.pack(side=tk.LEFT, padx=(4, 10))

        self.blur_check = tk.Checkbutton(
            opts_row1,
            text="Fundo borrado",
            variable=self.blur_bg_var,
            bg=UI_SURFACE,
            fg=UI_TEXT,
            selectcolor=UI_INPUT,
            activebackground=UI_SURFACE,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 9),
            cursor="hand2",
            command=lambda: self._schedule_preview(immediate=True),
        )
        self.blur_check.pack(side=tk.LEFT)

        opts_row2 = tk.Frame(opts, bg=UI_SURFACE)
        opts_row2.pack(fill=tk.X, pady=(5, 0))

        self.bottom_bar_check = tk.Checkbutton(
            opts_row2,
            text="Barra inferior",
            variable=self.bottom_bar_var,
            bg=UI_SURFACE,
            fg=UI_TEXT,
            selectcolor=UI_INPUT,
            activebackground=UI_SURFACE,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 9),
            cursor="hand2",
            command=self._update_bottom_bar_state,
        )
        self.bottom_bar_check.pack(side=tk.LEFT)

        self.bar_color_btn = tk.Button(
            opts_row2,
            text="Cor",
            command=self.choose_bar_color,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=3,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.bar_color_btn.pack(side=tk.LEFT, padx=(6, 4))

        self.bar_text_entry = tk.Entry(
            opts_row2,
            textvariable=self.bottom_bar_text_var,
            width=14,
            bg=UI_INPUT,
            fg=UI_TEXT,
            disabledbackground=UI_SURFACE,
            disabledforeground="#7c8089",
            insertbackground=UI_TEXT,
            relief=tk.FLAT,
            bd=4,
            highlightthickness=1,
            highlightbackground=UI_BORDER,
            highlightcolor=UI_PRIMARY,
            font=("Segoe UI", 8),
        )
        self.bar_text_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        self.bar_presets_btn = tk.Menubutton(
            opts_row2,
            text="Presets ▾",
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            disabledforeground="#6f737c",
            relief=tk.FLAT,
            bd=0,
            padx=7,
            pady=3,
            font=("Segoe UI", 8),
            cursor="hand2",
        )
        bar_menu = tk.Menu(
            self.bar_presets_btn,
            tearoff=0,
            bg=UI_SURFACE,
            fg=UI_TEXT,
            activebackground=UI_PRIMARY,
            activeforeground=UI_TEXT,
            bd=0,
        )
        for label, value in BOTTOM_BAR_TEXT_PRESETS:
            bar_menu.add_command(
                label=label,
                command=lambda v=value: self.bottom_bar_text_var.set(v),
            )
        bar_menu.add_separator()
        for label, hex_color in BOTTOM_BAR_COLOR_PRESETS:
            bar_menu.add_command(
                label=label,
                command=lambda c=hex_color: self.set_bar_color(c),
            )
        bar_menu.add_separator()
        bar_menu.add_command(
            label="Escolher cor personalizada…",
            command=self.choose_bar_color,
        )
        self.bar_presets_btn.configure(menu=bar_menu)
        self.bar_presets_btn.pack(side=tk.RIGHT)

        self._update_bar_color_button()
        self._update_bottom_bar_state()

        # Pasta de saída
        out_frame = tk.Frame(left, bg=UI_BG)
        out_frame.grid(row=10, column=0, sticky="ew", pady=(0, 8))
        out_frame.columnconfigure(0, weight=1)

        self.same_folder_check = tk.Checkbutton(
            out_frame,
            text="Salvar na mesma pasta da imagem",
            variable=self.same_folder_var,
            bg=UI_BG,
            fg=UI_TEXT,
            selectcolor=UI_INPUT,
            activebackground=UI_BG,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 9),
            cursor="hand2",
            command=self._update_output_dir_state,
        )
        self.same_folder_check.grid(row=0, column=0, columnspan=2, sticky="w")

        self.out_dir_entry = tk.Entry(
            out_frame,
            textvariable=self.output_dir_var,
            bg=UI_INPUT,
            fg=UI_MUTED,
            disabledbackground=UI_SURFACE,
            disabledforeground="#7c8089",
            insertbackground=UI_TEXT,
            relief=tk.FLAT,
            bd=5,
            highlightthickness=1,
            highlightbackground=UI_BORDER,
            font=("Segoe UI", 8),
        )
        self.out_dir_entry.grid(row=1, column=0, sticky="ew", pady=(3, 0), padx=(0, 6))
        self.choose_dir_btn = tk.Button(
            out_frame,
            text="Pasta…",
            command=self.choose_output_dir,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=10,
            pady=4,
            font=("Segoe UI", 8),
            cursor="hand2",
        )
        self.choose_dir_btn.grid(row=1, column=1, pady=(3, 0))
        self._update_output_dir_state()

        cleanup_row = tk.Frame(out_frame, bg=UI_BG)
        cleanup_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))

        self.auto_cleanup_check = tk.Checkbutton(
            cleanup_row,
            text="Auto-limpar",
            variable=self.auto_cleanup_var,
            bg=UI_BG,
            fg=UI_TEXT,
            selectcolor=UI_INPUT,
            activebackground=UI_BG,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 8),
            cursor="hand2",
            command=self._update_cleanup_state,
        )
        self.auto_cleanup_check.pack(side=tk.LEFT)

        tk.Label(cleanup_row, text="Dias:", bg=UI_BG, fg=UI_MUTED, font=("Segoe UI", 8)).pack(
            side=tk.LEFT, padx=(6, 2)
        )
        self.cleanup_days_spin = tk.Spinbox(
            cleanup_row,
            from_=0,
            to=365,
            increment=1,
            width=3,
            textvariable=self.cleanup_days_var,
            bg=UI_INPUT,
            fg=UI_TEXT,
            disabledbackground=UI_SURFACE,
            disabledforeground="#7c8089",
            insertbackground=UI_TEXT,
            buttonbackground=UI_BTN,
            relief=tk.FLAT,
            bd=2,
            font=("Segoe UI", 8),
        )
        self.cleanup_days_spin.pack(side=tk.LEFT)

        tk.Label(cleanup_row, text="Máx:", bg=UI_BG, fg=UI_MUTED, font=("Segoe UI", 8)).pack(
            side=tk.LEFT, padx=(8, 2)
        )
        self.cleanup_max_spin = tk.Spinbox(
            cleanup_row,
            from_=0,
            to=500,
            increment=1,
            width=3,
            textvariable=self.cleanup_max_files_var,
            bg=UI_INPUT,
            fg=UI_TEXT,
            disabledbackground=UI_SURFACE,
            disabledforeground="#7c8089",
            insertbackground=UI_TEXT,
            buttonbackground=UI_BTN,
            relief=tk.FLAT,
            bd=2,
            font=("Segoe UI", 8),
        )
        self.cleanup_max_spin.pack(side=tk.LEFT)

        self.cleanup_now_btn = tk.Button(
            cleanup_row,
            text="Limpar agora",
            command=lambda: self.run_cleanup(quiet=False),
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=2,
            font=("Segoe UI", 8),
            cursor="hand2",
        )
        self.cleanup_now_btn.pack(side=tk.RIGHT)
        self._update_cleanup_state()

        # Botão principal
        self.generate_btn = tk.Button(
            left,
            text="Gerar Vídeo(s) MP4  (Ctrl+Enter)",
            command=self.start_generation,
            bg=UI_PRIMARY,
            fg=UI_TEXT,
            activebackground=UI_PRIMARY_HOVER,
            activeforeground=UI_TEXT,
            disabledforeground="#cfd3f7",
            relief=tk.FLAT,
            bd=0,
            pady=10,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        )
        self.generate_btn.grid(row=11, column=0, sticky="ew", pady=(0, 7))

        # Ações rápidas pós-geração
        actions = tk.Frame(left, bg=UI_BG)
        actions.grid(row=12, column=0, sticky="ew", pady=(0, 5))
        actions.columnconfigure(0, weight=1)
        actions.columnconfigure(1, weight=1)

        self.copy_btn = tk.Button(
            actions,
            text="Copiar p/ Discord (Ctrl+V)",
            command=self.copy_last_outputs,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            disabledforeground="#6f737c",
            relief=tk.FLAT,
            bd=0,
            pady=6,
            font=("Segoe UI", 9),
            state=tk.DISABLED,
            cursor="hand2",
        )
        self.copy_btn.grid(row=0, column=0, sticky="ew", padx=(0, 5))

        self.open_folder_btn = tk.Button(
            actions,
            text="Abrir Pasta",
            command=self.open_last_folder,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            disabledforeground="#6f737c",
            relief=tk.FLAT,
            bd=0,
            pady=6,
            font=("Segoe UI", 9),
            state=tk.DISABLED,
            cursor="hand2",
        )
        self.open_folder_btn.grid(row=0, column=1, sticky="ew", padx=(5, 0))

        # Status
        self.status_label = tk.Label(
            left,
            textvariable=self.status_var,
            bg=UI_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
            justify=tk.LEFT,
            wraplength=420,
        )
        self.status_label.grid(row=13, column=0, sticky="ew", pady=(2, 0))

        # ----- Coluna direita (prévia ao vivo do 1º frame) -----
        right = tk.Frame(container, bg=UI_SURFACE, padx=14, pady=12)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        prev_head = tk.Frame(right, bg=UI_SURFACE)
        prev_head.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        tk.Label(
            prev_head,
            text="Prévia do 1º frame (capa no Discord)",
            bg=UI_SURFACE,
            fg=UI_TEXT,
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT)
        tk.Label(
            prev_head,
            textvariable=self.preview_info_var,
            bg=UI_SURFACE,
            fg=UI_MUTED,
            font=("Segoe UI", 8),
            anchor="e",
        ).pack(side=tk.RIGHT)

        self.preview_canvas = tk.Canvas(
            right,
            bg="#111214",
            highlightthickness=1,
            highlightbackground=UI_BORDER,
            bd=0,
        )
        self.preview_canvas.grid(row=1, column=0, sticky="nsew")

        tk.Label(
            right,
            text=(
                "O ▶ e a barra inferior na prévia indicam onde o Discord exibe os controles "
                "(não são gravados no vídeo)."
            ),
            bg=UI_SURFACE,
            fg=UI_MUTED,
            font=("Segoe UI", 8),
            wraplength=460,
            justify=tk.LEFT,
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", pady=(8, 0))

    def _collect_config(self) -> dict:
        return {
            "mode": get_cover_mode(self.mode_var.get()).key,
            "title": self.title_var.get(),
            "comment_font_auto": bool(self.comment_font_auto_var.get()),
            "comment_font_size": self.comment_font_size_var.get(),
            "cover_duration": self.cover_dur_var.get(),
            "image_duration": self.image_dur_var.get(),
            "blur_bg": bool(self.blur_bg_var.get()),
            "bottom_bar": bool(self.bottom_bar_var.get()),
            "bottom_bar_color": parse_hex_color(self.bottom_bar_color_var.get())[0],
            "bottom_bar_text": self.bottom_bar_text_var.get(),
            "comment_history": self.comment_history,
            "auto_cleanup": bool(self.auto_cleanup_var.get()),
            "cleanup_max_days": self.cleanup_days_var.get(),
            "cleanup_max_files": self.cleanup_max_files_var.get(),
            "generated_files": self.generated_files,
            "same_folder": bool(self.same_folder_var.get()),
            "output_dir": self.output_dir_var.get(),
            "minimize_to_tray": bool(self.minimize_to_tray_var.get()),
            "global_hotkey_enabled": bool(self.global_hotkey_enabled_var.get()),
            "global_hotkey": self.global_hotkey_var.get(),
            "auto_clear_on_copy": bool(self.auto_clear_on_copy_var.get()),
        }

    def _schedule_save(self) -> None:
        if self._save_after_id is not None:
            try:
                self.root.after_cancel(self._save_after_id)
            except tk.TclError:
                pass
            self._save_after_id = None
        try:
            self._save_after_id = self.root.after(250, self._save_config_now)
        except tk.TclError:
            pass

    def _save_config_now(self) -> None:
        if self._save_after_id is not None:
            try:
                self.root.after_cancel(self._save_after_id)
            except tk.TclError:
                pass
            self._save_after_id = None
        save_config(self._collect_config(), self.config_path)

    def _bind_events(self) -> None:
        self.title_var.trace_add("write", lambda *_: (self._schedule_preview(), self._schedule_save()))
        self.comment_font_size_var.trace_add("write", lambda *_: (self._schedule_preview(), self._schedule_save()))
        self.cover_dur_var.trace_add("write", lambda *_: (self._update_preview_info(), self._schedule_save()))
        self.image_dur_var.trace_add("write", lambda *_: (self._update_preview_info(), self._schedule_save()))
        self.mode_var.trace_add("write", lambda *_: self._schedule_save())
        self.comment_font_auto_var.trace_add("write", lambda *_: self._schedule_save())
        self.blur_bg_var.trace_add("write", lambda *_: self._schedule_save())
        self.bottom_bar_var.trace_add("write", lambda *_: self._schedule_save())
        self.bottom_bar_color_var.trace_add("write", lambda *_: (self._update_bar_color_button(), self._schedule_preview(), self._schedule_save()))
        self.bottom_bar_text_var.trace_add("write", lambda *_: (self._schedule_preview(), self._schedule_save()))
        self.auto_cleanup_var.trace_add("write", lambda *_: self._schedule_save())
        self.cleanup_days_var.trace_add("write", lambda *_: self._schedule_save())
        self.cleanup_max_files_var.trace_add("write", lambda *_: self._schedule_save())
        self.same_folder_var.trace_add("write", lambda *_: self._schedule_save())
        self.output_dir_var.trace_add("write", lambda *_: self._schedule_save())
        self.minimize_to_tray_var.trace_add("write", lambda *_: self._schedule_save())
        self.global_hotkey_enabled_var.trace_add("write", lambda *_: (self._update_settings_button(), self._schedule_save()))
        self.global_hotkey_var.trace_add("write", lambda *_: (self._update_settings_button(), self._schedule_save()))
        self.auto_clear_on_copy_var.trace_add("write", lambda *_: self._schedule_save())

        self.comment_text.bind("<<Modified>>", self._on_comment_modified)
        self.comment_text.bind("<Down>", self._on_comment_down)
        self.comment_text.bind("<Up>", self._on_comment_up)
        self.comment_text.bind("<Tab>", self._on_comment_tab)
        self.comment_text.bind("<Escape>", self._on_comment_escape)
        self.comment_text.bind("<Control-space>", lambda _e: (self.toggle_history_popup(force_open=True), "break")[1])
        self.preview_canvas.bind("<Configure>", lambda _e: self._schedule_preview(immediate=True))

        self.root.bind("<Button-1>", self._on_root_click, add="+")
        self.root.bind("<Configure>", self._on_root_configure, add="+")
        self.root.bind("<Unmap>", self._on_root_unmap, add="+")
        self.root.bind_all("<Control-Return>", self._on_ctrl_enter)
        self.root.bind_all("<Control-v>", self._on_paste_shortcut)
        self.root.bind_all("<Control-V>", self._on_paste_shortcut)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def set_mode(self, mode_key: str) -> None:
        mode_cfg = get_cover_mode(mode_key)
        self.mode_var.set(mode_cfg.key)
        self._update_mode_buttons()

        current_title = self.title_var.get().strip()
        default_titles = {m.default_title for m in COVER_MODES.values()}
        if not current_title or current_title in default_titles:
            self.title_var.set(mode_cfg.default_title)

        if self._history_popup is not None:
            if self._history_popup_manual:
                self._show_history_popup(
                    filter_comment_phrases(self.comment_history, mode_cfg.key, ""),
                    manual=True,
                )
            else:
                self._hide_history_popup()

        self._schedule_preview(immediate=True)

    def _update_mode_buttons(self) -> None:
        active_key = get_cover_mode(self.mode_var.get()).key
        for key, btn in self._mode_buttons.items():
            cfg = COVER_MODES[key]
            if key == active_key:
                btn.configure(
                    bg=cfg.accent_hex,
                    fg=cfg.badge_fg_hex,
                    activebackground=cfg.accent_hex,
                    activeforeground=cfg.badge_fg_hex,
                )
            else:
                btn.configure(
                    bg=UI_BTN,
                    fg=UI_TEXT,
                    activebackground=UI_BTN_HOVER,
                    activeforeground=UI_TEXT,
                )

    def set_bar_color(self, hex_color: str) -> None:
        norm_hex, _rgb = parse_hex_color(hex_color)
        self.bottom_bar_color_var.set(norm_hex)
        self._update_bar_color_button()
        self._schedule_preview(immediate=True)

    def choose_bar_color(self) -> None:
        current_hex, _ = parse_hex_color(self.bottom_bar_color_var.get())
        chosen = colorchooser.askcolor(
            color=current_hex,
            title="Cor da barra inferior",
            parent=self.root,
        )
        if chosen and chosen[1]:
            self.set_bar_color(chosen[1])

    def _update_bar_color_button(self) -> None:
        if not hasattr(self, "bar_color_btn"):
            return
        norm_hex, rgb = parse_hex_color(self.bottom_bar_color_var.get())
        fg_hex = contrasting_text_hex(rgb, muted=False)
        self.bar_color_btn.configure(
            bg=norm_hex,
            fg=fg_hex,
            activebackground=norm_hex,
            activeforeground=fg_hex,
        )

    def _update_bottom_bar_state(self) -> None:
        state = tk.NORMAL if self.bottom_bar_var.get() else tk.DISABLED
        self.bar_color_btn.configure(state=state)
        self.bar_text_entry.configure(state=state)
        self.bar_presets_btn.configure(state=state)
        if hasattr(self, "preview_canvas"):
            self._schedule_preview(immediate=True)

    def _parse_cleanup_limits(self) -> tuple[float, int]:
        try:
            days = float(self.cleanup_days_var.get().replace(",", "."))
        except ValueError:
            days = float(DEFAULT_CLEANUP_MAX_DAYS)
        try:
            max_files = int(float(self.cleanup_max_files_var.get().replace(",", ".")))
        except ValueError:
            max_files = DEFAULT_CLEANUP_MAX_FILES
        return max(0.0, days), max(0, max_files)

    def _update_cleanup_state(self) -> None:
        state = tk.NORMAL if self.auto_cleanup_var.get() else tk.DISABLED
        self.cleanup_days_spin.configure(state=state)
        self.cleanup_max_spin.configure(state=state)

    def run_cleanup(
        self,
        protect_paths: set[Path] | None = None,
        quiet: bool = False,
        now: float | None = None,
    ) -> list[Path]:
        before = list(self.generated_files)
        self.generated_files = discover_legacy_output_files(self.generated_files, self.app_output_dir)
        max_days, max_files = self._parse_cleanup_limits()
        remaining, deleted = cleanup_generated_files(
            self.generated_files,
            max_age_days=max_days,
            max_files=max_files,
            protect_paths=protect_paths,
            now=now,
        )
        self.generated_files = remaining
        if deleted or remaining != before:
            self._save_config_now()

        if deleted:
            deleted_keys = {_norm_path_key(p) for p in deleted}
            self.last_outputs = [p for p in self.last_outputs if _norm_path_key(p) not in deleted_keys and p.exists()]
            if not self.last_outputs:
                self.copy_btn.configure(state=tk.DISABLED)
                self.open_folder_btn.configure(state=tk.DISABLED)

        if not quiet:
            if deleted:
                self._set_status(f"Limpeza concluída: {len(deleted)} vídeo(s) antigo(s) removido(s).", UI_SUCCESS)
            else:
                self._set_status("Nenhum arquivo antigo para remover.", UI_MUTED)
        elif deleted:
            self._set_status(f"Auto-limpeza: {len(deleted)} vídeo(s) antigo(s) removido(s).", UI_MUTED)
        return deleted

    def _update_comment_font_state(self) -> None:
        state = tk.DISABLED if self.comment_font_auto_var.get() else tk.NORMAL
        self.comment_font_spin.configure(state=state)
        if self._preview_after_id is not None or hasattr(self, "preview_canvas"):
            self._schedule_preview(immediate=True)

    def _get_comment_font_size(self) -> int | None:
        if self.comment_font_auto_var.get():
            return None
        try:
            raw = int(float(self.comment_font_size_var.get().replace(",", ".")))
        except ValueError:
            raw = DEFAULT_MANUAL_COMMENT_FONT_SIZE
        return max(14, min(140, raw))

    # -------------------------------------------------------------------------
    # Histórico de frases por modo & Autocomplete
    # -------------------------------------------------------------------------

    @staticmethod
    def _point_in_widget(widget: tk.Misc | None, x_root: int, y_root: int) -> bool:
        if widget is None:
            return False
        try:
            if not widget.winfo_exists() or not widget.winfo_ismapped():
                return False
            wx = widget.winfo_rootx()
            wy = widget.winfo_rooty()
            return wx <= x_root <= wx + widget.winfo_width() and wy <= y_root <= wy + widget.winfo_height()
        except tk.TclError:
            return False

    def _on_root_click(self, event) -> None:
        if self._history_popup is None:
            return
        xr, yr = event.x_root, event.y_root
        if (
            self._point_in_widget(self._history_popup, xr, yr)
            or self._point_in_widget(self.comment_text, xr, yr)
            or self._point_in_widget(self.history_btn, xr, yr)
        ):
            return
        self._hide_history_popup()

    def _on_root_configure(self, event) -> None:
        if event.widget is self.root and self._history_popup is not None:
            self._hide_history_popup()

    def toggle_history_popup(self, force_open: bool = False) -> None:
        if not force_open and self._history_popup is not None and self._history_popup_manual:
            self._hide_history_popup()
            return
        mode_key = get_cover_mode(self.mode_var.get()).key
        phrases = filter_comment_phrases(self.comment_history, mode_key, "")
        self._show_history_popup(phrases, manual=True)

    def _update_autocomplete(self) -> None:
        if self._suppress_autocomplete:
            return
        query = self._get_comment().strip()
        if not query:
            if not self._history_popup_manual:
                self._hide_history_popup()
            return
        mode_key = get_cover_mode(self.mode_var.get()).key
        matches = filter_comment_phrases(self.comment_history, mode_key, query, exclude_exact=True)
        if matches:
            self._show_history_popup(matches, manual=False)
        else:
            self._hide_history_popup()

    def _hide_history_popup(self) -> None:
        popup = self._history_popup
        self._history_popup = None
        self._history_popup_items = []
        self._history_popup_rows = []
        self._history_popup_index = -1
        self._history_popup_manual = False
        if popup is not None:
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except tk.TclError:
                pass

    def _show_history_popup(self, matches: list[str], manual: bool = False) -> None:
        self._hide_history_popup()
        mode_cfg = get_cover_mode(self.mode_var.get())
        self._history_popup_manual = manual
        self._history_popup_items = list(matches)
        self._history_popup_index = 0 if matches else -1

        self.comment_text.update_idletasks()
        popup_w = max(320, self.comment_text.winfo_width())
        anchor_x = self.comment_text.winfo_rootx()
        anchor_y = self.comment_text.winfo_rooty() + self.comment_text.winfo_height() + 2

        popup = tk.Toplevel(self.root)
        popup.overrideredirect(True)
        try:
            popup.attributes("-topmost", True)
        except tk.TclError:
            pass
        popup.configure(bg=UI_BORDER)
        self._history_popup = popup

        inner = tk.Frame(popup, bg=UI_SURFACE)
        inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        # Cabeçalho
        head = tk.Frame(inner, bg=UI_INPUT, padx=8, pady=4)
        head.pack(fill=tk.X)
        heading_prefix = "Frases salvas" if manual else "Sugestões"
        tk.Label(
            head,
            text=f"{heading_prefix} ({mode_cfg.button_label})",
            bg=UI_INPUT,
            fg=mode_cfg.accent_hex,
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT)
        tk.Label(
            head,
            text="↑↓ • Tab • Esc",
            bg=UI_INPUT,
            fg=UI_MUTED,
            font=("Segoe UI", 7),
            anchor="e",
        ).pack(side=tk.RIGHT)

        # Lista de frases (até ~6 linhas visíveis com scroll)
        if not matches:
            tk.Label(
                inner,
                text=(
                    f"Nenhuma frase salva para {mode_cfg.button_label} ainda.\n"
                    "(Elas são salvas automaticamente ao gerar.)"
                ),
                bg=UI_SURFACE,
                fg=UI_MUTED,
                font=("Segoe UI", 8),
                justify=tk.CENTER,
                padx=12,
                pady=14,
            ).pack(fill=tk.X)
        else:
            row_h = 28
            visible_rows = min(6, len(matches))
            list_h = visible_rows * row_h + 4
            list_host = tk.Frame(inner, bg=UI_SURFACE)
            list_host.pack(fill=tk.X)

            p_canvas = tk.Canvas(
                list_host,
                bg=UI_SURFACE,
                highlightthickness=0,
                bd=0,
                height=list_h,
                width=popup_w - 2,
            )
            p_inner = tk.Frame(p_canvas, bg=UI_SURFACE)
            p_win = p_canvas.create_window((0, 0), window=p_inner, anchor="nw")

            if len(matches) > 6:
                p_scroll = tk.Scrollbar(list_host, orient=tk.VERTICAL, command=p_canvas.yview)
                p_canvas.configure(yscrollcommand=p_scroll.set)
                p_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
                p_scroll.pack(side=tk.RIGHT, fill=tk.Y)
            else:
                p_canvas.pack(fill=tk.BOTH, expand=True)

            p_inner.bind("<Configure>", lambda _e: p_canvas.configure(scrollregion=p_canvas.bbox("all")))
            p_canvas.bind("<Configure>", lambda e: p_canvas.itemconfigure(p_win, width=e.width))

            def _on_popup_wheel(event) -> None:
                if len(matches) > 6:
                    delta = -1 if event.delta > 0 else 1
                    p_canvas.yview_scroll(delta, "units")

            p_canvas.bind("<MouseWheel>", _on_popup_wheel)

            for idx, phrase in enumerate(matches):
                preview = " ⏎ ".join(line.strip() for line in phrase.splitlines() if line.strip())
                if len(preview) > 52:
                    preview = preview[:51].rstrip() + "…"

                row = tk.Frame(p_inner, bg=UI_SURFACE, padx=6, pady=3, cursor="hand2")
                row.pack(fill=tk.X)

                lbl = tk.Label(
                    row,
                    text=preview,
                    bg=UI_SURFACE,
                    fg=UI_TEXT,
                    font=("Segoe UI", 9),
                    anchor="w",
                    cursor="hand2",
                )
                lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 6))

                del_btn = tk.Button(
                    row,
                    text="×",
                    command=lambda p=phrase: self._delete_history_phrase(p),
                    bg=UI_BTN,
                    fg=UI_TEXT,
                    activebackground=UI_DANGER,
                    activeforeground=UI_TEXT,
                    relief=tk.FLAT,
                    bd=0,
                    width=2,
                    pady=0,
                    font=("Segoe UI", 8, "bold"),
                    cursor="hand2",
                )
                del_btn.pack(side=tk.RIGHT)

                for w in (row, lbl):
                    w.bind("<Button-1>", lambda _e, p=phrase: self._apply_history_phrase(p))
                    w.bind("<Enter>", lambda _e, i=idx: self._set_history_highlight(i))
                    w.bind("<MouseWheel>", _on_popup_wheel)
                del_btn.bind("<MouseWheel>", _on_popup_wheel)

                self._history_popup_rows.append((row, lbl, del_btn))

            self._set_history_highlight(self._history_popup_index)

        # Rodapé de ações (salvar frase atual / limpar modo)
        if manual:
            foot = tk.Frame(inner, bg=UI_INPUT, padx=6, pady=5)
            foot.pack(fill=tk.X)
            has_current = bool(self._get_comment().strip())
            has_saved = bool(self.comment_history.get(mode_cfg.key))
            tk.Button(
                foot,
                text="+ Salvar atual",
                command=self._save_current_comment_phrase,
                bg=UI_BTN,
                fg=UI_TEXT,
                activebackground=UI_PRIMARY,
                activeforeground=UI_TEXT,
                disabledforeground="#6f737c",
                relief=tk.FLAT,
                bd=0,
                padx=8,
                pady=3,
                font=("Segoe UI", 8),
                state=tk.NORMAL if has_current else tk.DISABLED,
                cursor="hand2",
            ).pack(side=tk.LEFT)
            tk.Button(
                foot,
                text=f"Limpar ({mode_cfg.button_label})",
                command=self._clear_mode_history,
                bg=UI_BTN,
                fg=UI_TEXT,
                activebackground=UI_DANGER,
                activeforeground=UI_TEXT,
                disabledforeground="#6f737c",
                relief=tk.FLAT,
                bd=0,
                padx=8,
                pady=3,
                font=("Segoe UI", 8),
                state=tk.NORMAL if has_saved else tk.DISABLED,
                cursor="hand2",
            ).pack(side=tk.RIGHT)

        popup.update_idletasks()
        popup_h = popup.winfo_reqheight()
        screen_h = self.root.winfo_screenheight()
        if anchor_y + popup_h > screen_h - 32:
            anchor_y = max(8, self.comment_text.winfo_rooty() - popup_h - 2)
        popup.geometry(f"{popup_w}x{popup_h}+{anchor_x}+{anchor_y}")

    def _set_history_highlight(self, idx: int) -> None:
        if not self._history_popup_rows:
            self._history_popup_index = -1
            return
        self._history_popup_index = max(0, min(len(self._history_popup_rows) - 1, idx))
        for i, (row, lbl, del_btn) in enumerate(self._history_popup_rows):
            if i == self._history_popup_index:
                row.configure(bg=UI_PRIMARY)
                lbl.configure(bg=UI_PRIMARY, fg=UI_TEXT)
                del_btn.configure(bg=UI_PRIMARY_HOVER)
            else:
                row.configure(bg=UI_SURFACE)
                lbl.configure(bg=UI_SURFACE, fg=UI_TEXT)
                del_btn.configure(bg=UI_BTN)

    def _move_history_highlight(self, step: int) -> None:
        if not self._history_popup_rows:
            return
        next_idx = (self._history_popup_index + step) % len(self._history_popup_rows)
        self._set_history_highlight(next_idx)

    def _apply_history_phrase(self, phrase: str) -> None:
        self._suppress_autocomplete = True
        try:
            self.comment_text.delete("1.0", tk.END)
            self.comment_text.insert("1.0", phrase)
            self.comment_text.edit_modified(False)
        finally:
            self._suppress_autocomplete = False
        self._hide_history_popup()
        self.comment_text.focus_set()
        self._schedule_preview(immediate=True)

    def _save_current_comment_phrase(self) -> None:
        mode_key = get_cover_mode(self.mode_var.get()).key
        if record_comment_phrase(self.comment_history, mode_key, self._get_comment()):
            self._save_config_now()
            self._set_status(f"Frase salva em {get_cover_mode(mode_key).button_label}.", UI_SUCCESS)
            self._show_history_popup(
                filter_comment_phrases(self.comment_history, mode_key, ""),
                manual=True,
            )

    def _delete_history_phrase(self, phrase: str) -> None:
        mode_key = get_cover_mode(self.mode_var.get()).key
        if delete_comment_phrase(self.comment_history, mode_key, phrase):
            self._save_config_now()
            if self._history_popup_manual:
                self._show_history_popup(
                    filter_comment_phrases(self.comment_history, mode_key, ""),
                    manual=True,
                )
            else:
                self._update_autocomplete()

    def _clear_mode_history(self) -> None:
        mode_cfg = get_cover_mode(self.mode_var.get())
        self.comment_history[mode_cfg.key] = []
        self._save_config_now()
        self._set_status(f"Frases salvas de {mode_cfg.button_label} limpas.", UI_MUTED)
        self._show_history_popup([], manual=True)

    def _on_comment_down(self, _event=None):
        if self._history_popup is not None and self._history_popup_items:
            self._move_history_highlight(1)
            return "break"
        return None

    def _on_comment_up(self, _event=None):
        if self._history_popup is not None and self._history_popup_items:
            self._move_history_highlight(-1)
            return "break"
        return None

    def _on_comment_tab(self, _event=None):
        if self._history_popup is not None and self._history_popup_items:
            idx = self._history_popup_index if self._history_popup_index >= 0 else 0
            self._apply_history_phrase(self._history_popup_items[idx])
            return "break"
        return None

    def _on_comment_escape(self, _event=None):
        if self._history_popup is not None:
            self._hide_history_popup()
            return "break"
        return None

    # -------------------------------------------------------------------------
    # Bandeja do Sistema (Tray), Atalho Global e Modais de Confirmação
    # -------------------------------------------------------------------------

    def _update_settings_button(self) -> None:
        if not hasattr(self, "settings_btn"):
            return
        hk = self.global_hotkey_var.get().strip() or DEFAULT_GLOBAL_HOTKEY
        enabled = self.global_hotkey_enabled_var.get()
        if not enabled:
            self.settings_btn.configure(text="⚙ Atalho off", fg=UI_MUTED)
        elif self._hotkey_error:
            self.settings_btn.configure(text=f"⚠ {hk}", fg="#f0b232")
        else:
            self.settings_btn.configure(text=f"⚙ {hk}", fg=UI_TEXT)

    def _sync_tray_and_hotkey(self, force_tray: bool | None = None, hotkey_paused: bool = False) -> tuple[bool, str]:
        tray_on = self.minimize_to_tray_var.get() if force_tray is None else bool(force_tray)
        hk_on = self.global_hotkey_enabled_var.get()
        hk_str = self.global_hotkey_var.get().strip() or DEFAULT_GLOBAL_HOTKEY
        if self.tray_service is not None:
            self._hotkey_registered, self._hotkey_error = self.tray_service.configure(
                tray_enabled=tray_on,
                hotkey_enabled=hk_on,
                hotkey_str=hk_str,
                hotkey_paused=hotkey_paused,
            )
        else:
            self._hotkey_registered = False
            self._hotkey_error = ""
        self._update_settings_button()
        return self._hotkey_registered, self._hotkey_error

    def _on_root_unmap(self, event) -> None:
        if event.widget is not self.root:
            return
        if not IS_WINDOWS or not self.minimize_to_tray_var.get():
            return
        if self._is_quitting or self._hidden_to_tray:
            return
        try:
            if self.root.state() == "iconic":
                self.root.after(10, self._hide_to_tray)
        except tk.TclError:
            pass

    def _hide_to_tray(self) -> None:
        if not IS_WINDOWS or self._is_quitting:
            return
        self._sync_tray_and_hotkey(force_tray=True)
        self._hide_history_popup()
        self._hidden_to_tray = True
        try:
            self.root.withdraw()
        except tk.TclError:
            pass

    def _restore_from_tray(self) -> None:
        self._hidden_to_tray = False
        bring_tk_window_to_front(self.root)
        if not self.minimize_to_tray_var.get():
            self._sync_tray_and_hotkey(force_tray=False)

    def _on_tray_service_event(self, action: str) -> None:
        if self._is_quitting:
            return
        if action == "show":
            self._restore_from_tray()
        elif action == "hotkey_paste":
            self.paste_from_global_hotkey()
        elif action == "quit":
            self._on_close()

    def _center_modal(self, win: tk.Toplevel) -> None:
        try:
            win.update_idletasks()
            rx = self.root.winfo_rootx()
            ry = self.root.winfo_rooty()
            rw = max(self.root.winfo_width(), 400)
            rh = max(self.root.winfo_height(), 300)
            ww = win.winfo_reqwidth()
            wh = win.winfo_reqheight()
            x = max(20, rx + (rw - ww) // 2)
            y = max(20, ry + (rh - wh) // 2)
            win.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    def open_tray_hotkey_dialog(self) -> None:
        if self._settings_dialog is not None:
            try:
                if self._settings_dialog.winfo_exists():
                    self._settings_dialog.lift()
                    self._settings_dialog.focus_force()
                    return
            except tk.TclError:
                pass
            self._settings_dialog = None

        dlg = tk.Toplevel(self.root)
        self._settings_dialog = dlg
        dlg.title("Bandeja, Atalho Global e Fila")
        dlg.configure(bg=UI_BG)
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        if IS_WINDOWS and APP_ICON_ICO.is_file():
            try:
                dlg.iconbitmap(default=str(APP_ICON_ICO))
            except tk.TclError:
                pass

        capturing = {"active": False}
        key_bind_id: dict[str, str | None] = {"id": None}

        body = tk.Frame(dlg, bg=UI_BG, padx=18, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        # Seção 1: Bandeja do sistema
        tk.Label(
            body,
            text="Bandeja do sistema (Tray)",
            bg=UI_BG,
            fg=UI_TEXT,
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 4))
        tk.Checkbutton(
            body,
            text="Minimizar para a bandeja do sistema (Tray) ao minimizar a janela",
            variable=self.minimize_to_tray_var,
            bg=UI_BG,
            fg=UI_TEXT,
            selectcolor=UI_INPUT,
            activebackground=UI_BG,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 9),
            cursor="hand2",
            command=lambda: self._sync_tray_and_hotkey(),
        ).pack(anchor="w", pady=(0, 12))

        # Seção 2: Atalho global
        tk.Label(
            body,
            text="Atalho global (abrir interface e colar)",
            bg=UI_BG,
            fg=UI_TEXT,
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 4))

        hk_enabled_check = tk.Checkbutton(
            body,
            text="Ativar atalho global para abrir e colar mídia",
            variable=self.global_hotkey_enabled_var,
            bg=UI_BG,
            fg=UI_TEXT,
            selectcolor=UI_INPUT,
            activebackground=UI_BG,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        hk_enabled_check.pack(anchor="w", pady=(0, 6))

        hk_row = tk.Frame(body, bg=UI_BG)
        hk_row.pack(fill=tk.X, pady=(0, 4))

        hotkey_display = tk.Label(
            hk_row,
            text=self.global_hotkey_var.get(),
            bg=UI_INPUT,
            fg=UI_TEXT,
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=6,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=UI_BORDER,
            anchor="center",
        )
        hotkey_display.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        record_btn = tk.Button(
            hk_row,
            text="Gravar atalho",
            bg=UI_PRIMARY,
            fg=UI_TEXT,
            activebackground=UI_PRIMARY_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        record_btn.pack(side=tk.LEFT, padx=(0, 6))

        reset_btn = tk.Button(
            hk_row,
            text="Padrão",
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=10,
            pady=6,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        reset_btn.pack(side=tk.LEFT)

        hotkey_status_lbl = tk.Label(
            body,
            text="",
            bg=UI_BG,
            fg=UI_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
            wraplength=410,
            justify=tk.LEFT,
        )
        hotkey_status_lbl.pack(fill=tk.X, pady=(0, 12))

        def refresh_hotkey_ui() -> None:
            hk_enabled = self.global_hotkey_enabled_var.get()
            hk_str = self.global_hotkey_var.get().strip() or DEFAULT_GLOBAL_HOTKEY
            if capturing["active"]:
                hotkey_display.configure(
                    text="Pressione o novo atalho… (Esc cancela)",
                    fg="#f0b232",
                    highlightbackground="#f0b232",
                )
                record_btn.configure(text="Cancelar", state=tk.NORMAL)
                reset_btn.configure(state=tk.DISABLED)
                hotkey_status_lbl.configure(
                    text="Ex.: Ctrl+Shift+V, Ctrl+Alt+C, Alt+V ou F9 (use ao menos um modificador).",
                    fg=UI_MUTED,
                )
                return

            hotkey_display.configure(
                text=hk_str,
                fg=UI_TEXT if hk_enabled else UI_MUTED,
                highlightbackground=UI_BORDER,
            )
            record_btn.configure(text="Gravar atalho", state=tk.NORMAL if hk_enabled else tk.DISABLED)
            reset_btn.configure(state=tk.NORMAL if hk_enabled else tk.DISABLED)

            if not hk_enabled:
                hotkey_status_lbl.configure(text="Atalho global desativado.", fg=UI_MUTED)
            elif not IS_WINDOWS or self.tray_service is None:
                hotkey_status_lbl.configure(
                    text="Atalho global disponível apenas no Windows em execução normal.",
                    fg=UI_MUTED,
                )
            elif self._hotkey_registered:
                hotkey_status_lbl.configure(
                    text=f"✓ Ativo globalmente ({hk_str}).",
                    fg=UI_SUCCESS,
                )
            else:
                hotkey_status_lbl.configure(
                    text=self._hotkey_error or "Não foi possível registrar o atalho.",
                    fg=UI_DANGER,
                )

        def stop_capture(apply_sync: bool = True) -> None:
            if capturing["active"]:
                capturing["active"] = False
                if key_bind_id["id"] is not None:
                    try:
                        dlg.unbind("<KeyPress>", key_bind_id["id"])
                    except tk.TclError:
                        pass
                    key_bind_id["id"] = None
            if apply_sync:
                self._sync_tray_and_hotkey(hotkey_paused=False)
            refresh_hotkey_ui()

        def on_capture_key(event):
            if not capturing["active"]:
                return None
            keysym = str(getattr(event, "keysym", "") or "").lower()
            if keysym == "escape":
                stop_capture(apply_sync=True)
                return "break"
            combo = capture_hotkey_from_tk_event(event)
            if combo is None:
                hotkey_status_lbl.configure(
                    text="Combinação inválida. Use Ctrl/Alt/Shift/Win + tecla (ou F1–F12).",
                    fg="#f0b232",
                )
                return "break"
            self.global_hotkey_var.set(combo)
            self._save_config_now()
            stop_capture(apply_sync=True)
            return "break"

        def toggle_capture() -> None:
            if capturing["active"]:
                stop_capture(apply_sync=True)
                return
            capturing["active"] = True
            self._sync_tray_and_hotkey(hotkey_paused=True)
            key_bind_id["id"] = dlg.bind("<KeyPress>", on_capture_key)
            refresh_hotkey_ui()
            dlg.focus_force()

        def reset_hotkey() -> None:
            self.global_hotkey_var.set(DEFAULT_GLOBAL_HOTKEY)
            self._save_config_now()
            self._sync_tray_and_hotkey(hotkey_paused=False)
            refresh_hotkey_ui()

        def on_toggle_hk() -> None:
            if capturing["active"]:
                stop_capture(apply_sync=False)
            self._sync_tray_and_hotkey(hotkey_paused=False)
            refresh_hotkey_ui()

        hk_enabled_check.configure(command=on_toggle_hk)
        record_btn.configure(command=toggle_capture)
        reset_btn.configure(command=reset_hotkey)

        # Seção 3: Limpeza ao copiar
        tk.Label(
            body,
            text="Limpeza da fila ao copiar",
            bg=UI_BG,
            fg=UI_TEXT,
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 4))
        tk.Checkbutton(
            body,
            text="Limpar a fila automaticamente ao clicar em 'Copiar p/ Discord' (sem popup)",
            variable=self.auto_clear_on_copy_var,
            bg=UI_BG,
            fg=UI_TEXT,
            selectcolor=UI_INPUT,
            activebackground=UI_BG,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(anchor="w", pady=(0, 14))

        def close_dlg() -> None:
            if capturing["active"]:
                stop_capture(apply_sync=True)
            else:
                self._sync_tray_and_hotkey(hotkey_paused=False)
            self._save_config_now()
            self._settings_dialog = None
            try:
                dlg.grab_release()
            except tk.TclError:
                pass
            dlg.destroy()

        btn_row = tk.Frame(body, bg=UI_BG)
        btn_row.pack(fill=tk.X)
        tk.Button(
            btn_row,
            text="Fechar",
            command=close_dlg,
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=16,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        dlg.protocol("WM_DELETE_WINDOW", close_dlg)
        refresh_hotkey_ui()
        self._center_modal(dlg)
        dlg.focus_force()

    def _ask_clear_queue_before_paste(self, existing_count: int) -> str:
        """Retorna 'clear', 'keep' ou 'cancel'."""
        result = {"action": "cancel"}
        dlg = tk.Toplevel(self.root)
        dlg.title("Mídia já na fila")
        dlg.configure(bg=UI_BG)
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        if IS_WINDOWS and APP_ICON_ICO.is_file():
            try:
                dlg.iconbitmap(default=str(APP_ICON_ICO))
            except tk.TclError:
                pass

        body = tk.Frame(dlg, bg=UI_BG, padx=20, pady=16)
        body.pack(fill=tk.BOTH, expand=True)
        tk.Label(
            body,
            text=(
                f"Já existe(m) {existing_count} mídia(s) na fila atual.\n"
                "Deseja limpar a lista antes de colar o novo conteúdo?"
            ),
            bg=UI_BG,
            fg=UI_TEXT,
            font=("Segoe UI", 10),
            justify=tk.LEFT,
            wraplength=390,
        ).pack(anchor="w", pady=(0, 14))

        def finish(choice: str) -> None:
            result["action"] = choice
            try:
                dlg.grab_release()
            except tk.TclError:
                pass
            dlg.destroy()

        btns = tk.Frame(body, bg=UI_BG)
        btns.pack(fill=tk.X)
        tk.Button(
            btns,
            text="Limpar e colar",
            command=lambda: finish("clear"),
            bg=UI_PRIMARY,
            fg=UI_TEXT,
            activebackground=UI_PRIMARY_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(0, 6))
        tk.Button(
            btns,
            text="Manter e adicionar",
            command=lambda: finish("keep"),
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=6,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(0, 6))
        tk.Button(
            btns,
            text="Cancelar",
            command=lambda: finish("cancel"),
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=6,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side=tk.LEFT)

        dlg.bind("<Return>", lambda _e: finish("clear"))
        dlg.bind("<Escape>", lambda _e: finish("cancel"))
        dlg.protocol("WM_DELETE_WINDOW", lambda: finish("cancel"))
        self._center_modal(dlg)
        dlg.focus_force()
        self.root.wait_window(dlg)
        return result["action"]

    def _ask_clear_queue_after_copy(
        self,
        copied_count: int,
        queue_count: int,
    ) -> tuple[bool, bool]:
        """Retorna (should_clear, remember_auto_clear)."""
        result = {"clear": False, "remember": False}
        dlg = tk.Toplevel(self.root)
        dlg.title("Limpar fila após copiar?")
        dlg.configure(bg=UI_BG)
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        if IS_WINDOWS and APP_ICON_ICO.is_file():
            try:
                dlg.iconbitmap(default=str(APP_ICON_ICO))
            except tk.TclError:
                pass

        remember_var = tk.BooleanVar(value=False)

        body = tk.Frame(dlg, bg=UI_BG, padx=20, pady=16)
        body.pack(fill=tk.BOTH, expand=True)
        tk.Label(
            body,
            text=(
                f"{copied_count} arquivo(s) copiado(s) para a área de transferência!\n\n"
                f"Deseja limpar a(s) {queue_count} mídia(s) atual(is) da fila?"
            ),
            bg=UI_BG,
            fg=UI_TEXT,
            font=("Segoe UI", 10),
            justify=tk.LEFT,
            wraplength=390,
        ).pack(anchor="w", pady=(0, 10))

        tk.Checkbutton(
            body,
            text="Limpar a lista automaticamente ao copiar (sem mostrar este aviso)",
            variable=remember_var,
            bg=UI_BG,
            fg=UI_MUTED,
            selectcolor=UI_INPUT,
            activebackground=UI_BG,
            activeforeground=UI_TEXT,
            font=("Segoe UI", 8),
            cursor="hand2",
        ).pack(anchor="w", pady=(0, 14))

        def finish(should_clear: bool) -> None:
            result["clear"] = should_clear
            result["remember"] = bool(remember_var.get())
            try:
                dlg.grab_release()
            except tk.TclError:
                pass
            dlg.destroy()

        btns = tk.Frame(body, bg=UI_BG)
        btns.pack(fill=tk.X)
        tk.Button(
            btns,
            text="Sim, limpar lista",
            command=lambda: finish(True),
            bg=UI_PRIMARY,
            fg=UI_TEXT,
            activebackground=UI_PRIMARY_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(0, 6))
        tk.Button(
            btns,
            text="Não, manter",
            command=lambda: finish(False),
            bg=UI_BTN,
            fg=UI_TEXT,
            activebackground=UI_BTN_HOVER,
            activeforeground=UI_TEXT,
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=6,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side=tk.LEFT)

        dlg.bind("<Return>", lambda _e: finish(True))
        dlg.bind("<Escape>", lambda _e: finish(False))
        dlg.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        self._center_modal(dlg)
        dlg.focus_force()
        self.root.wait_window(dlg)
        return result["clear"], result["remember"]

    def _read_clipboard_media(self) -> tuple[str, object]:
        """Lê mídia suportada do clipboard: ('paths', list[str]) | ('image', PIL.Image) | ('none', None)."""
        try:
            clip = ImageGrab.grabclipboard()
        except Exception:
            clip = None

        if isinstance(clip, list) and clip:
            media_paths = [
                str(p) for p in clip if Path(str(p)).suffix.lower() in SUPPORTED_EXTENSIONS
            ]
            if media_paths:
                return "paths", media_paths

        if isinstance(clip, Image.Image):
            return "image", clip

        return "none", None

    def _append_clipboard_image(self, clip: Image.Image) -> None:
        self._clipboard_counter += 1
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stem = f"colado_{stamp}_{self._clipboard_counter}"
        pil_img = clip.convert("RGBA") if _has_transparency(clip) else clip.convert("RGB")
        thumb_photo, dims = build_queue_thumbnail(pil_img)
        item = QueueItem(
            display_name=f"[Clipboard] {stem}.png",
            path=None,
            image=pil_img,
            base_stem=stem,
            dimensions=dims or (clip.width, clip.height),
            thumb_photo=thumb_photo,
        )
        self.queue.append(item)
        self._refresh_queue_ui(select_last=True)
        self._set_status(f"Imagem colada da área de transferência ({clip.width}×{clip.height}).")

    def paste_from_global_hotkey(self) -> None:
        self._restore_from_tray()
        if self.is_generating:
            self._set_status("Aguarde a geração atual terminar antes de colar nova mídia.", "#f0b232")
            return
        if self._hotkey_paste_dialog_open:
            return

        kind, payload = self._read_clipboard_media()
        if kind == "none":
            self._set_status(
                "Interface aberta pelo atalho, mas a área de transferência não contém imagem ou vídeo suportado."
            )
            return

        if self.queue:
            self._hotkey_paste_dialog_open = True
            try:
                action = self._ask_clear_queue_before_paste(len(self.queue))
            finally:
                self._hotkey_paste_dialog_open = False
            if action == "cancel":
                self._set_status("Colagem cancelada.")
                return
            if action == "clear":
                self.clear_queue(silent=True)

        if kind == "paths":
            self.add_paths(payload)  # type: ignore[arg-type]
        elif kind == "image":
            self._append_clipboard_image(payload)  # type: ignore[arg-type]

    # -------------------------------------------------------------------------
    # Eventos & Gerenciamento da Fila
    # -------------------------------------------------------------------------

    def _on_close(self) -> None:
        if self._is_quitting:
            return
        self._is_quitting = True
        if self._settings_dialog is not None:
            try:
                if self._settings_dialog.winfo_exists():
                    self._settings_dialog.destroy()
            except tk.TclError:
                pass
            self._settings_dialog = None
        if self.tray_service is not None:
            self.tray_service.stop()
        self._hide_history_popup()
        self._save_config_now()
        self.drop_target.detach()
        self.root.destroy()

    def _on_comment_modified(self, _event=None) -> None:
        if self.comment_text.edit_modified():
            self.comment_text.edit_modified(False)
            self._schedule_preview()
            self._update_autocomplete()

    def _on_ctrl_enter(self, _event=None) -> str:
        self.start_generation()
        return "break"

    def _on_paste_shortcut(self, event=None):
        focused = self.root.focus_get()
        is_text_input = isinstance(focused, (tk.Entry, tk.Text))

        kind, payload = self._read_clipboard_media()
        if kind == "paths":
            self.add_paths(payload)  # type: ignore[arg-type]
            return "break"
        if kind == "image":
            self._append_clipboard_image(payload)  # type: ignore[arg-type]
            return "break"

        if is_text_input:
            # Mantém o comportamento padrão de colar texto nos campos Entry/Text
            return None

        self._set_status("A área de transferência não contém uma imagem suportada.")
        return "break"

    def _update_output_dir_state(self) -> None:
        state = tk.DISABLED if self.same_folder_var.get() else tk.NORMAL
        self.out_dir_entry.configure(state=state)
        self.choose_dir_btn.configure(state=state)

    def choose_output_dir(self) -> None:
        chosen = filedialog.askdirectory(
            title="Escolha a pasta para salvar os vídeos",
            initialdir=self.output_dir_var.get() or str(Path.cwd()),
        )
        if chosen:
            self.output_dir_var.set(str(Path(chosen).resolve()))

    def select_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Selecione imagens ou vídeos",
            filetypes=FILE_DIALOG_TYPES,
        )
        if paths:
            self.add_paths(list(paths))

    def add_paths(self, raw_paths: list[str]) -> None:
        added = 0
        skipped = 0
        existing_paths = {item.path.resolve() for item in self.queue if item.path is not None}

        for raw in raw_paths:
            path = Path(raw)
            if not path.exists() or not path.is_file():
                skipped += 1
                continue
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                skipped += 1
                continue
            resolved = path.resolve()
            if resolved in existing_paths:
                continue
            existing_paths.add(resolved)

            if is_video_path(resolved):
                vinfo = VideoInfo()
                frame: Image.Image | None = None
                ff_exe = find_ffmpeg()
                if ff_exe:
                    vinfo = probe_video_info(resolved, ffmpeg_path=ff_exe)
                    try:
                        frame = extract_video_frame(resolved, duration=vinfo.duration, ffmpeg_path=ff_exe)
                    except Exception:
                        frame = None
                thumb_photo, dims = build_queue_thumbnail(frame if frame is not None else resolved, is_video=True)
                self.queue.append(
                    QueueItem(
                        display_name=path.name,
                        path=resolved,
                        base_stem=path.stem,
                        dimensions=dims,
                        thumb_photo=thumb_photo,
                        is_video=True,
                        video_duration=vinfo.duration,
                        preview_frame=frame,
                    )
                )
            else:
                thumb_photo, dims = build_queue_thumbnail(resolved, is_video=False)
                self.queue.append(
                    QueueItem(
                        display_name=path.name,
                        path=resolved,
                        base_stem=path.stem,
                        dimensions=dims,
                        thumb_photo=thumb_photo,
                        is_video=False,
                    )
                )
            added += 1

        if added:
            self._refresh_queue_ui(select_last=True)
            msg = f"{added} arquivo(s) adicionado(s) à fila."
            if skipped:
                msg += f" ({skipped} ignorado(s) por formato não suportado.)"
            self._set_status(msg)
        elif skipped:
            self._set_status("Nenhum arquivo de imagem ou vídeo suportado encontrado.")

    def _on_queue_mousewheel(self, event) -> None:
        inner_h = self.queue_inner.winfo_height()
        canvas_h = self.queue_canvas.winfo_height()
        if inner_h <= canvas_h or canvas_h <= 1:
            return
        delta = -1 if event.delta > 0 else 1
        self.queue_canvas.yview_scroll(delta, "units")

    def remove_index(self, idx: int) -> None:
        if 0 <= idx < len(self.queue):
            del self.queue[idx]
            if self.selected_index is not None:
                if idx == self.selected_index:
                    self.selected_index = min(idx, len(self.queue) - 1) if self.queue else None
                elif idx < self.selected_index:
                    self.selected_index -= 1
            self._cached_preview_key = None
            self._refresh_queue_ui(select_last=False)

    def remove_selected(self) -> None:
        if self.selected_index is None:
            return
        self.remove_index(self.selected_index)

    def clear_queue(self, silent: bool = False) -> None:
        if not self.queue:
            return
        self.queue.clear()
        self.selected_index = None
        self._cached_preview_key = None
        self._cached_content_img = None
        self._refresh_queue_ui(select_last=False)
        if not silent:
            self._set_status("Fila limpa.")

    def _select_queue_index(self, idx: int) -> None:
        if not (0 <= idx < len(self.queue)):
            return
        self.selected_index = idx
        self._update_queue_selection_styles()
        self._schedule_preview(immediate=True)

    def _update_queue_selection_styles(self) -> None:
        for idx, row_info in enumerate(self._queue_rows):
            active = idx == self.selected_index
            bg = UI_PRIMARY if active else UI_INPUT
            sub_fg = "#e0e3ff" if active else UI_MUTED
            btn_bg = UI_PRIMARY_HOVER if active else UI_BTN
            row_info["row"].configure(bg=bg)
            row_info["thumb"].configure(bg=bg)
            row_info["text_frame"].configure(bg=bg)
            row_info["title"].configure(bg=bg, fg=UI_TEXT)
            row_info["sub"].configure(bg=bg, fg=sub_fg)
            row_info["remove"].configure(bg=btn_bg)

    def _refresh_queue_ui(self, select_last: bool = False) -> None:
        for child in self.queue_inner.winfo_children():
            child.destroy()
        self._queue_rows.clear()

        self.queue_label.configure(text=f"Fila de mídia ({len(self.queue)})")

        if not self.queue:
            self.selected_index = None
            empty = tk.Label(
                self.queue_inner,
                text="Nenhuma imagem ou vídeo na fila",
                bg=UI_INPUT,
                fg=UI_MUTED,
                font=("Segoe UI", 8),
                pady=34,
            )
            empty.pack(fill=tk.BOTH, expand=True)
            empty.bind("<MouseWheel>", self._on_queue_mousewheel)
            self.queue_canvas.yview_moveto(0.0)
            self._schedule_preview(immediate=True)
            return

        if select_last:
            self.selected_index = len(self.queue) - 1
        elif self.selected_index is None or self.selected_index >= len(self.queue):
            self.selected_index = 0

        for idx, item in enumerate(self.queue):
            if item.thumb_photo is None:
                source = item.preview_frame if item.preview_frame is not None else (
                    item.path if item.path is not None else item.image
                )
                if source is not None:
                    item.thumb_photo, dims = build_queue_thumbnail(source, is_video=item.is_video)
                    if item.dimensions is None:
                        item.dimensions = dims

            row = tk.Frame(
                self.queue_inner,
                bg=UI_INPUT,
                padx=6,
                pady=4,
                cursor="hand2",
            )
            row.pack(fill=tk.X, expand=True, padx=2, pady=(2 if idx == 0 else 1, 1))

            thumb_lbl = tk.Label(
                row,
                image=item.thumb_photo,
                bg=UI_INPUT,
                bd=0,
                highlightthickness=0,
                cursor="hand2",
            )
            thumb_lbl.pack(side=tk.LEFT, padx=(0, 8))

            text_frame = tk.Frame(row, bg=UI_INPUT, cursor="hand2")
            text_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            title_lbl = tk.Label(
                text_frame,
                text=item.display_name,
                bg=UI_INPUT,
                fg=UI_TEXT,
                font=("Segoe UI", 9, "bold"),
                anchor="w",
                cursor="hand2",
            )
            title_lbl.pack(fill=tk.X)

            if item.is_video:
                dur_txt = format_media_duration(item.video_duration)
                vid_tag = f"Vídeo {dur_txt}" if dur_txt else "Vídeo"
                sub_text = (
                    f"{item.dimensions[0]}×{item.dimensions[1]} • {vid_tag}"
                    if item.dimensions is not None
                    else vid_tag
                )
            elif item.dimensions is not None:
                sub_text = f"{item.dimensions[0]}×{item.dimensions[1]}"
                if item.path is None:
                    sub_text += " • Clipboard"
            else:
                sub_text = "Clipboard" if item.path is None else "Imagem"

            sub_lbl = tk.Label(
                text_frame,
                text=sub_text,
                bg=UI_INPUT,
                fg=UI_MUTED,
                font=("Segoe UI", 8),
                anchor="w",
                cursor="hand2",
            )
            sub_lbl.pack(fill=tk.X)

            remove_btn = tk.Button(
                row,
                text="×",
                command=lambda i=idx: self.remove_index(i),
                bg=UI_BTN,
                fg=UI_TEXT,
                activebackground=UI_DANGER,
                activeforeground=UI_TEXT,
                relief=tk.FLAT,
                bd=0,
                width=2,
                pady=1,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
            )
            remove_btn.pack(side=tk.RIGHT, padx=(6, 0))

            for w in (row, thumb_lbl, text_frame, title_lbl, sub_lbl):
                w.bind("<Button-1>", lambda _e, i=idx: self._select_queue_index(i))
                w.bind("<MouseWheel>", self._on_queue_mousewheel)
            remove_btn.bind("<MouseWheel>", self._on_queue_mousewheel)

            self._queue_rows.append(
                {
                    "row": row,
                    "thumb": thumb_lbl,
                    "text_frame": text_frame,
                    "title": title_lbl,
                    "sub": sub_lbl,
                    "remove": remove_btn,
                }
            )

        self._update_queue_selection_styles()
        self.queue_inner.update_idletasks()
        self.queue_canvas.configure(scrollregion=self.queue_canvas.bbox("all"))
        if select_last:
            self.queue_canvas.yview_moveto(1.0)

        self._schedule_preview(immediate=True)

    def _get_comment(self) -> str:
        return self.comment_text.get("1.0", "end-1c")

    def _parse_durations(self) -> tuple[float, float]:
        try:
            cover_d = float(self.cover_dur_var.get().replace(",", "."))
        except ValueError:
            cover_d = DEFAULT_COVER_DURATION
        try:
            img_d = float(self.image_dur_var.get().replace(",", "."))
        except ValueError:
            img_d = DEFAULT_IMAGE_DURATION
        cover_d = max(0.1, min(10.0, cover_d))
        img_d = max(0.5, min(60.0, img_d))
        return cover_d, img_d

    def _set_status(self, text: str, color: str = UI_MUTED) -> None:
        self.status_var.set(text)
        self.status_label.configure(fg=color)

    # -------------------------------------------------------------------------
    # Prévia ao vivo do Frame 0
    # -------------------------------------------------------------------------

    def _get_preview_content_image(self) -> tuple[Image.Image, bool, int]:
        """Retorna (content_img, is_placeholder, bottom_bar_h) para prévia rápida."""
        use_bar = bool(self.bottom_bar_var.get())
        bar_color, _ = parse_hex_color(self.bottom_bar_color_var.get())
        bar_text = self.bottom_bar_text_var.get()
        selected = self._get_selected_item()
        if selected is not None:
            item = selected
            item_use_bar = False if item.is_video else use_bar
            key = (
                ("path", str(item.path), item_use_bar, bar_color, bar_text)
                if item.path
                else ("mem", id(item), item_use_bar, bar_color, bar_text)
            )
            if self._cached_preview_key == key and self._cached_content_img is not None:
                return self._cached_content_img, False, self._cached_bar_h
            try:
                source = (
                    item.preview_frame
                    if item.is_video
                    else (item.path if item.path is not None else item.image)
                )
                if source is not None:
                    content, bar_h = prepare_content_frame_with_bar(
                        source,
                        bottom_bar=item_use_bar,
                        bottom_bar_color=bar_color,
                        bottom_bar_text=bar_text,
                    )
                    self._cached_preview_key = key
                    self._cached_content_img = content
                    self._cached_bar_h = bar_h
                    return content, False, bar_h
            except Exception:
                pass

        placeholder_use_bar = False if (selected is not None and selected.is_video) else use_bar
        key = ("placeholder", 1280, 720, placeholder_use_bar, bar_color, bar_text)
        if self._cached_preview_key == key and self._cached_content_img is not None:
            return self._cached_content_img, True, self._cached_bar_h

        # Placeholder escuro sutil (útil se o usuário testar "Fundo borrado" sem imagem)
        placeholder_raw = Image.new("RGB", (1280, 720), (36, 40, 52))
        pdraw = ImageDraw.Draw(placeholder_raw)
        pdraw.ellipse((140, 80, 560, 500), fill=(115, 58, 72))
        pdraw.ellipse((720, 210, 1140, 630), fill=(52, 74, 118))
        placeholder, bar_h = prepare_content_frame_with_bar(
            placeholder_raw,
            bottom_bar=placeholder_use_bar,
            bottom_bar_color=bar_color,
            bottom_bar_text=bar_text,
        )
        self._cached_preview_key = key
        self._cached_content_img = placeholder
        self._cached_bar_h = bar_h
        return placeholder, True, bar_h

    def _schedule_preview(self, immediate: bool = False) -> None:
        if self._preview_after_id is not None:
            self.root.after_cancel(self._preview_after_id)
            self._preview_after_id = None

        if immediate:
            self._render_preview()
        else:
            self._preview_after_id = self.root.after(120, self._render_preview)

    def _get_selected_item(self) -> QueueItem | None:
        if self.selected_index is not None and 0 <= self.selected_index < len(self.queue):
            return self.queue[self.selected_index]
        return None

    def _update_preview_info(self, size: tuple[int, int] | None = None, is_placeholder: bool = False) -> None:
        cover_d, img_d = self._parse_durations()
        if size is None:
            if self._cached_content_img is not None:
                size = self._cached_content_img.size
            else:
                size = (1280, 720)
            is_placeholder = self._cached_preview_key is not None and self._cached_preview_key[0] == "placeholder"
        selected = self._get_selected_item()
        if selected is not None and selected.is_video and not is_placeholder:
            dur_lbl = format_media_duration(selected.video_duration)
            cover_str = f"{cover_d:.1f}s".replace(".", ",")
            vid_txt = f"Vídeo {dur_lbl}" if dur_lbl else "Vídeo"
            self.preview_info_var.set(f"{size[0]}×{size[1]} • {vid_txt} (+{cover_str} capa)")
            return
        total_d = cover_d + img_d
        dur_str = f"{total_d:.1f}s".replace(".", ",")
        prefix = "Exemplo " if is_placeholder else ""
        self.preview_info_var.set(f"{prefix}{size[0]}×{size[1]} • {dur_str} total")

    def _render_preview(self) -> None:
        self._preview_after_id = None
        cw = self.preview_canvas.winfo_width()
        ch = self.preview_canvas.winfo_height()
        if cw < 40 or ch < 40:
            cw, ch = 480, 420

        content_img, is_placeholder, bar_h = self._get_preview_content_image()
        selected = self._get_selected_item()
        is_video = bool(selected is not None and selected.is_video and not is_placeholder)
        video_dur = selected.video_duration if (selected is not None and is_video) else None
        bar_color, _ = parse_hex_color(self.bottom_bar_color_var.get())
        bar_text = self.bottom_bar_text_var.get()
        cover_img = render_cover_frame(
            content_img,
            title=self.title_var.get(),
            comment=self._get_comment(),
            blur_bg=self.blur_bg_var.get(),
            mode=self.mode_var.get(),
            comment_font_size=self._get_comment_font_size(),
            bottom_bar_h=bar_h,
            bottom_bar_color=bar_color,
            bottom_bar_text=bar_text,
            is_video=is_video,
            video_duration=video_dur,
        )

        self._update_preview_info(content_img.size, is_placeholder)

        pad = 16
        avail_w = max(40, cw - pad * 2)
        avail_h = max(40, ch - pad * 2)
        scale = min(avail_w / cover_img.width, avail_h / cover_img.height, 1.0)
        disp_w = max(1, int(round(cover_img.width * scale)))
        disp_h = max(1, int(round(cover_img.height * scale)))

        thumb = cover_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
        bar_ratio = (bar_h / cover_img.height) if bar_h > 0 else 0.0
        thumb = _draw_preview_play_overlay(thumb, bottom_bar_ratio=bar_ratio)
        self._preview_photo = ImageTk.PhotoImage(thumb)
        self.preview_canvas.delete("all")
        self.preview_canvas.create_image(cw // 2, ch // 2, image=self._preview_photo, anchor=tk.CENTER)

    # -------------------------------------------------------------------------
    # Geração em Background & Ações Pós-Geração
    # -------------------------------------------------------------------------

    def _resolve_output_path(
        self,
        item: QueueItem,
        fallback_dir: Path,
        use_same_folder: bool,
        mode: str = DEFAULT_MODE,
    ) -> Path:
        suffix = get_cover_mode(mode).file_suffix
        out_name = f"{item.base_stem}{suffix}.mp4"
        if use_same_folder and item.path is not None:
            candidate = item.path.parent / out_name
            if candidate.resolve() == item.path.resolve():
                candidate = item.path.parent / f"{item.base_stem}{suffix}_censored.mp4"
            return candidate
        fallback_dir.mkdir(parents=True, exist_ok=True)
        return fallback_dir / out_name

    def start_generation(self) -> None:
        if self.is_generating:
            return
        if not self.queue:
            self._set_status("Adicione pelo menos uma imagem ou vídeo antes de gerar.", UI_DANGER)
            return

        mode = self.mode_var.get()
        mode_cfg = get_cover_mode(mode)
        title = self.title_var.get().strip() or mode_cfg.default_title
        comment = self._get_comment()
        comment_font_size = self._get_comment_font_size()
        cover_d, img_d = self._parse_durations()
        blur_bg = self.blur_bg_var.get()
        bottom_bar = self.bottom_bar_var.get()
        bottom_bar_color, _ = parse_hex_color(self.bottom_bar_color_var.get())
        bottom_bar_text = self.bottom_bar_text_var.get()
        use_same = self.same_folder_var.get()
        fallback_dir = Path(self.output_dir_var.get().strip() or (Path.cwd() / "output"))
        items = list(self.queue)

        if comment.strip():
            record_comment_phrase(self.comment_history, mode, comment)

        self._save_config_now()

        self.is_generating = True
        self.generate_btn.configure(state=tk.DISABLED, text="Gerando…")
        self.copy_btn.configure(state=tk.DISABLED)
        self.open_folder_btn.configure(state=tk.DISABLED)
        self._set_status(f"Processando 0/{len(items)}…", UI_MUTED)

        thread = threading.Thread(
            target=self._run_generation_worker,
            args=(
                items,
                title,
                comment,
                cover_d,
                img_d,
                blur_bg,
                use_same,
                fallback_dir,
                mode,
                comment_font_size,
                bottom_bar,
                bottom_bar_color,
                bottom_bar_text,
            ),
            daemon=True,
        )
        thread.start()

    def _run_generation_worker(
        self,
        items: list[QueueItem],
        title: str,
        comment: str,
        cover_d: float,
        img_d: float,
        blur_bg: bool,
        use_same: bool,
        fallback_dir: Path,
        mode: str,
        comment_font_size: int | None,
        bottom_bar: bool,
        bottom_bar_color: str,
        bottom_bar_text: str,
    ) -> None:
        outputs: list[Path] = []
        errors: list[str] = []
        total = len(items)

        try:
            ffmpeg_exe = ensure_ffmpeg(
                progress_cb=lambda msg: self.root.after(0, lambda m=msg: self._set_status(m, UI_MUTED))
            )
        except Exception as exc:
            errors.append(f"FFmpeg: {exc}")
            self.root.after(0, lambda: self._on_generation_done(outputs, errors))
            return

        for idx, item in enumerate(items, start=1):
            self.root.after(
                0,
                lambda i=idx, name=item.display_name: self._set_status(
                    f"Codificando {i}/{total}: {name}…", UI_MUTED
                ),
            )
            try:
                source = item.path if item.path is not None else item.image
                if source is None:
                    raise ValueError("Item sem imagem válida.")
                out_path = self._resolve_output_path(item, fallback_dir, use_same, mode=mode)
                create_censored_video(
                    source=source,
                    output_path=out_path,
                    title=title,
                    comment=comment,
                    cover_duration=cover_d,
                    image_duration=img_d,
                    blur_bg=blur_bg,
                    fps=DEFAULT_FPS,
                    mode=mode,
                    comment_font_size=comment_font_size,
                    ffmpeg_path=ffmpeg_exe,
                    bottom_bar=bottom_bar,
                    bottom_bar_color=bottom_bar_color,
                    bottom_bar_text=bottom_bar_text,
                )
                outputs.append(out_path)
            except Exception as exc:
                errors.append(f"{item.display_name}: {exc}")

        self.root.after(0, lambda: self._on_generation_done(outputs, errors))

    def _on_generation_done(self, outputs: list[Path], errors: list[str]) -> None:
        self.is_generating = False
        self.generate_btn.configure(state=tk.NORMAL, text="Gerar Vídeo(s) MP4  (Ctrl+Enter)")
        self.last_outputs = outputs

        if outputs:
            self.generated_files = record_generated_files(self.generated_files, outputs)
            deleted: list[Path] = []
            if self.auto_cleanup_var.get():
                deleted = self.run_cleanup(protect_paths=set(outputs), quiet=True)
            else:
                self._save_config_now()

            self.copy_btn.configure(state=tk.NORMAL)
            self.open_folder_btn.configure(state=tk.NORMAL)
            total_size = sum(p.stat().st_size for p in outputs if p.exists())
            size_str = _format_size_kb(total_size)
            if len(outputs) == 1:
                msg = f"Pronto! {outputs[0].name} ({size_str})."
            else:
                msg = f"Pronto! {len(outputs)} vídeos gerados ({size_str} no total)."
            if deleted:
                msg += f" ({len(deleted)} antigo(s) removido(s).)"
            if errors:
                msg += f" Falharam: {len(errors)}."
                self._set_status(msg, UI_DANGER)
            else:
                self._set_status(msg, UI_SUCCESS)
        else:
            err_msg = errors[0] if errors else "Erro desconhecido ao gerar vídeo."
            self._set_status(f"Erro: {err_msg}", UI_DANGER)

        if errors:
            messagebox.showwarning(
                "Alguns vídeos falharam",
                "\n\n".join(errors[:5]),
            )

    def copy_last_outputs(self) -> None:
        valid = [p for p in self.last_outputs if p.exists()]
        if not valid:
            self._set_status("Nenhum arquivo gerado encontrado para copiar.", UI_DANGER)
            return
        try:
            copy_files_to_clipboard(valid)
            count = len(valid)
            if not self.queue:
                self._set_status(
                    f"{count} arquivo(s) copiado(s)! Agora é só colar (Ctrl+V) no Discord.",
                    UI_SUCCESS,
                )
                return

            if self.auto_clear_on_copy_var.get():
                self.clear_queue(silent=True)
                self._set_status(
                    f"{count} arquivo(s) copiado(s) e fila limpa! Agora é só colar (Ctrl+V) no Discord.",
                    UI_SUCCESS,
                )
                return

            self._set_status(
                f"{count} arquivo(s) copiado(s)! Agora é só colar (Ctrl+V) no Discord.",
                UI_SUCCESS,
            )
            should_clear, remember = self._ask_clear_queue_after_copy(count, len(self.queue))
            if should_clear:
                if remember:
                    self.auto_clear_on_copy_var.set(True)
                    self._save_config_now()
                self.clear_queue(silent=True)
                self._set_status(
                    f"{count} arquivo(s) copiado(s) e fila limpa! Agora é só colar (Ctrl+V) no Discord.",
                    UI_SUCCESS,
                )
        except Exception as exc:
            self._set_status(f"Erro ao copiar: {exc}", UI_DANGER)

    def open_last_folder(self) -> None:
        valid = [p for p in self.last_outputs if p.exists()]
        if not valid:
            self._set_status("Nenhum arquivo gerado encontrado para abrir a pasta.", UI_DANGER)
            return
        reveal_file_in_explorer(valid[-1])


def _set_windows_app_id() -> None:
    if not IS_WINDOWS:
        return
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
        shell32.SetCurrentProcessExplicitAppUserModelID("DiscordMediaCensor.App.1")
    except (OSError, AttributeError):
        pass


def main() -> None:
    _set_windows_app_id()
    root = tk.Tk()
    initial_files = sys.argv[1:] if len(sys.argv) > 1 else None
    CensorApp(root, initial_files=initial_files)
    root.mainloop()


if __name__ == "__main__":
    main()
