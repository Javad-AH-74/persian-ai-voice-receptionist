"""Pre-generate non-sensitive Persian receptionist prompts for zero-latency playback."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from typing import Any

from .tiny_ava import DEFAULT_CACHE, TinyAvaSettings, TinyAvaTTS


COMMON_PROMPTS = {
    "greeting": "سلام، وقتتون بخیر. من دستیار هوشمند مطب دکتر هستم. چطور می‌تونم کمکتون کنم؟",
    "ask_name": "حتماً. لطفاً نام و نام خانوادگی‌تون رو بفرمایید.",
    "ask_phone": "ممنون. شماره تماستون رو هم بفرمایید.",
    "checking_slots": "لطفاً چند لحظه صبر کنید تا زمان‌های خالی رو بررسی کنم.",
    "offer_slots": "این زمان‌ها خالی هستند. کدوم زمان براتون مناسب‌تره؟",
    "confirm_details": "لطفاً مشخصات و زمان نوبت رو تأیید کنید.",
    "booking_success": "نوبت شما با موفقیت ثبت شد.",
    "repeat": "متوجه نشدم. لطفاً دوباره بفرمایید.",
    "transfer": "برای راهنمایی بیشتر، تماس شما رو به مسئول پذیرش منتقل می‌کنم.",
    "goodbye": "ممنون از تماستون. روز خوبی داشته باشید.",
}


def cache_common_prompts(engine: Any, cache_dir: Path = DEFAULT_CACHE) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict[str, str]] = {}
    for prompt_id, text in COMMON_PROMPTS.items():
        audio_path = engine.synthesize(text, cache=True)
        manifest[prompt_id] = {"text": text, "audio": audio_path.name}
        print(f"{prompt_id}: {audio_path.name}")
    manifest_path = cache_dir / "manifest.json"
    temporary = manifest_path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(manifest_path)
    return manifest_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--voice", choices=("mana", "parisa"), default="mana")
    args = parser.parse_args()
    try:
        cache_dir = args.cache_dir.expanduser().resolve()
        manifest = cache_common_prompts(
            TinyAvaTTS(
                cache_dir=cache_dir,
                settings=TinyAvaSettings(voice=args.voice),
            ),
            cache_dir,
        )
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Prompt caching failed: {exc}", file=sys.stderr)
        return 1
    print(f"Cached prompt manifest: {manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
