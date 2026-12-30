#!/usr/bin/env python3
"""Demo of the wearable: type "color" to take the next photo from a folder and hear the answer.

  python assistant.py --input-dir iphone_photos [--white-card card.jpg] [--mute]
"""
import argparse
from pathlib import Path

import color_cli
from hindi import to_hindi
from listen import MIN_CONFIDENCE, listen
from speech import speak


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--white-card", type=Path)
    parser.add_argument("--mute", action="store_true")
    parser.add_argument("--lang", choices=["en", "hi"], default="en", help="answer language")
    parser.add_argument("--listen", action="store_true",
                        help="say the commands into the microphone (Windows)")
    args = parser.parse_args(argv)
    if not args.input_dir.is_dir():
        parser.error(f"not a folder: {args.input_dir}")
    gains = None
    if args.white_card:
        try:
            gains = color_cli.white_gains(args.white_card)
        except Exception as error:
            parser.error(f"white card: {error}")
    photos = sorted(p for p in args.input_dir.iterdir()
                    if p.suffix.lower() in color_cli.EXTENSIONS and not p.name.startswith("."))
    if not photos:
        parser.error("no photos in that folder")

    def say(text):
        if args.lang == "hi":
            text = to_hindi(text)
        print(text)
        if not args.mute and not speak(text, args.lang):
            print("(no offline voice found, text only)")

    last, taken = "Nothing to repeat yet.", 0
    misses = 0
    print('Commands: color, repeat, quit')
    while True:
        try:
            command = None
            if args.listen:
                print("Speak after the beep...")
                heard = listen()
                if heard and heard[0] and heard[1] >= MIN_CONFIDENCE:
                    command, misses = heard[0], 0
                    print(f"(heard: {command})")
                else:
                    misses += 1
                    if heard and heard[0]:
                        print(f"(not sure, sounded like {heard[0]}: {heard[1]}%)")
                    elif heard:
                        print("(heard nothing)")
                    if heard and misses < 3:
                        continue
                    print("(voice commands are not working, please type)")
                    args.listen = False
            if command is None:
                    print("(voice commands unavailable, please type)")
                    args.listen = False
            if command is None:
                command = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            break
        if command in ("quit", "exit"):
            break
        if command in ("color", "colour"):
            photo = photos[taken % len(photos)]
            taken += 1
            print(f"[{photo.name}]")
            last = color_cli.process(photo, gains=gains)[0]
            say(last)
        elif command == "repeat":
            say(last)
        else:
            say('Say "color", "repeat" or "quit".')


if __name__ == "__main__":
    main()
