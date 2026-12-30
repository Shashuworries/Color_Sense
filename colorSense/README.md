![ColourSense logo](docs/img/logo.png)

# ColourSense

**Offline colour descriptions for a wearable assistive camera.** A blind user says "Color", the device takes a photo, and this backend returns one short sentence to be spoken aloud.

`Python` · `NumPy + Pillow` · `No model download` · `No network at run time`

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt    # needs internet once
python color_cli.py --input-dir sample_images --output results.csv
```

For iPhone HEIC photos, install `requirements-optional.txt` as well. Without it, HEIC files are reported as unreadable.

The required output has the columns `image,response,time_taken_seconds`.

## Features

| Feature | How to use |
|---|---|
| Spoken-style colour sentence | Default |
| Low light, glare, washed-out and bad-file messages | Automatic |
| EXIF rotation, colour profiles, transparency, 16-bit images | Automatic |
| Pattern hint for checks and busy labels | Automatic |
| Names colours on multicoloured items | Automatic |
| Colour percentages for debugging | `--details details.csv` |
| Visual test sheet with thumbnails | `--report report.html` |
| Unit tests | `python -m unittest discover -s tests` |
| Speed, memory and match benchmark | `python benchmark.py` |
| Black item or dark room, from the camera light reading | Automatic |
| Hindi answers in the demo | `assistant.py --lang hi` |
| Spoken commands (Windows) | `assistant.py --listen` |

## Demo mode and spoken output

```bash
python assistant.py --input-dir sample_images
```

Type `color` to take the next photo from the folder and hear the answer, `repeat` to hear it again, or `quit`. It uses the operating system's offline voice. Add `--mute` for text only.

- `--lang hi` answers in Hindi. Speaking it needs a Hindi voice that the system speech engine can see; without one the Hindi text is shown only. The CSV stays in English.
- `--listen` (Windows) takes "color", "repeat" and "quit" from the microphone using the built-in offline recogniser. It beeps when ready, shows what it heard, and switches to typing after three failed tries. The first version looped without stopping on Windows; the fix passes unit tests but has not been confirmed with a microphone.

## Black item or dark room

When the frame is very dark, the backend reads the camera's brightness value from EXIF. A well-lit scene means the item is black; a very low value means the room is dark; in between, or with no EXIF, it says it cannot tell. The two thresholds are starting values, checked against one real dark-room photo and not yet against a real dark frame of a black item. Generated images carry no EXIF, so their results are unchanged.

## White-card calibration

Under a coloured light, photograph a sheet of white paper filling the frame, then pass it with `--white-card card.jpg` (works with `color_cli.py` and `assistant.py`). On a generated warm-light image, white read as beige without it and as white with it. It has not been tested on real photos. Use a card taken under the same light, or it will make colours worse.

## How it works

![Processing pipeline](docs/img/pipeline.png)

1. The image is decoded at reduced size, rotated using EXIF and converted to sRGB.
2. Dark and washed-out frames are answered with advice instead of a guess.
3. Pixels near the centre count more; pixels matching the border count less.
4. Small clipped highlights are ignored, and large ones trigger a glare warning.
5. Each pixel is labelled by lightness, chroma and hue in CIELAB.
6. The weighted shares become a sentence naming up to three colours.
7. If neighbouring pixels in the centre often differ in colour, it adds "It looks patterned."

## Scenarios

| Scenario | What the user needs | Behaviour |
|---|---|---|
| Choosing clothes | Main colour and pattern hint | "Mostly blue, with some white." |
| Similar items (folders, bottles, wires) | A short, distinct name | Colour with light or dark shade |
| Fruit and vegetables | Dominant colour | Colour only, no ripeness judgement |
| No light | No confident wrong answer | Asks for more light |
| Shiny packaging | A warning | Glare message |
| Failed capture | A clear next step | Asks to retake |

## Design decisions

| Approach | Advantage | Limitation |
|---|---|---|
| Average RGB | Very fast | Red and white average to pink |
| K-means | Finds dominant colours | Shadows split objects; clusters still need names |
| **CIELAB rules (chosen)** | Fast, repeatable, explainable | Hand-tuned boundaries |
| Segmentation model | Better object isolation | More memory and compute |
| Vision-language model | Richer description | Heavy; can invent details |

**No automatic white balance:** when one coloured object fills the frame, common methods can remove the very colour being asked about.

**Assumptions:** the item is near the centre, and speech output is in English.

## Results

The figures in this section come from **generated images**, measured on Linux with Python 3.12 and one Xeon 2.10 GHz vCPU. They check the logic and speed, not real-world accuracy.

![Match count](docs/img/outcomes.png)

![Time by resolution](docs/img/latency.png)

22 of 26 generated cases matched. Peak memory on these was about 60 MB.

Full-size iPhone HEIC photos are much heavier: on the same Linux machine the 12 test photos took a median of about 0.46 s each, with peak memory about 254 MB.

### Example outputs

![Sample inputs and responses](docs/img/gallery.png)

### What the classifier sees

![Colour shares](docs/img/shares.png)

### Failures

| Case | Expected | Got | Cause |
|---|---|---|---|
| Dim red | red | Low-light warning, maroon | Dim red and dark red look the same in one photo |
| Black item, lit frame | black | Black or too dark | Generated image has no camera light reading |
| Object at the edge | red | white | Centre assumption |
| White under warm light | white | beige | No white balance |

## Photo test results

12 iPhone HEIC photos that I took. Verdicts were judged by eye: **6 correct, 6 partly correct, 0 wrong.** This is a small set, not a general accuracy figure.

The dark denim rule, the pattern hint and the many-colours sentence were tuned after seeing these photos, so these results are not an independent test. One photo was replaced after the first run.

The expected column describes what a user would want to hear. It was written after the first runs.

![Photos used in the test](docs/img/real_photos.jpg)

| Photo | Content | Expected | Response | Verdict | Observation |
|---|---|---|---|---|---|
| IMG_8904 | Room with clothes rack | Several colours, or advice to point at one item | Mostly black, with some grey. | Partly | A whole scene, so dark areas dominate. |
| IMG_8905 | Blurred shelf | Advice to hold still and retake | Mostly grey, with some black. | Partly | No blur warning. |
| IMG_8906 | Dark room | Ask for more light | It is too dark to see the colour. Please add more light and try again. | Correct | Asks for more light. |
| IMG_8907 | Red checked shirt | Red and white check, patterned | Several colours: red, grey and pink. It looks patterned. | Correct | Red is named first. |
| IMG_8908 | Steel bottle in hand | Grey or silver | Several colours: black, dark grey and white. | Partly | Dim metal reads mostly as black. |
| IMG_8909 | Blue jeans | Dark blue | This looks navy blue. | Correct | Was read as black before the dark denim rule. |
| IMG_8910 | White cloth | White | This looks white. | Correct |  |
| IMG_8911 | Blue towel | Blue | This looks blue. | Correct |  |
| IMG_8924 | Black mouse | Black | This looks black. | Correct |  |
| IMG_8927 | Desk lamp scene | White (the lamp) | Several colours: grey and beige. | Partly | Describes the surroundings, not one item. |
| IMG_8928 | Desk lamp and holder | White (lamp and holder) | Mostly grey, with some white. | Partly | White holder is diluted by the background. |
| IMG_8929 | Bournvita jar | Mostly orange, with blue and yellow | Many colours, including red, brown and orange. | Partly | Names orange, but lists red and brown first. |

## Limitations and next steps

- Tune the dark-room thresholds on more real photos, or use a light sensor.
- Test white-card calibration on real photos under warm bulbs.
- Have a Hindi speaker check the wording, and add other languages.
- Connect a real camera and an always-on wake word.
- The system does not identify objects, shadows or light sources. It must not be used to read traffic signals or decide when it is safe to cross.
- Try a small segmentation model if backgrounds cause errors in real photos.
- Tune colour boundaries on labelled real photos.
- There is no blur detection: simple sharpness measures did not separate the blurred photo from a sharp, smooth object.
- The pattern hint can also react to clutter, and misses wide or faint stripes.
- HEIC decoding needs far more memory than JPEG; capturing smaller JPEGs on the device would avoid this.
- ARM wearable hardware has not been tested; unit tests have not been run on Windows.

## Project layout

```text
color_cli.py                 main program
assistant.py                 spoken "Color" demo
speech.py                    offline system voice
listen.py                    spoken commands (Windows)
hindi.py                     Hindi version of each answer
benchmark.py                 speed, memory and match check
requirements.txt             core dependencies
requirements-optional.txt    HEIC support
tests/                       unit tests
tools/make_assets.py         rebuilds these charts (needs matplotlib)
tools/make_pdf.py            rebuilds README.pdf
sample_images/               generated examples
sample_results.csv           output for those examples
docs/img/                    logo and charts
```
## Author

**Shashank**  
B.Tech in Computer Science (AI & ML), VIT Bhopal (Class of 2029)

I build practical, end-to-end prototypes across backend systems, full-stack web apps, and applied AI/ML—with a focus on clean architecture, automated testing, and honest documentation of real-world trade-offs. Currently seeking software, backend, and AI engineering internships.

- **Core Stack:** Python, C/C++, JavaScript/TypeScript, FastAPI, Express, Flask, SQLite, PostgreSQL, React, NumPy, Pillow, scikit-learn, TensorFlow/Keras
- **Interests:** System design, edge/offline AI, cybersecurity, and product engineering
- **GitHub:** [github.com/Shashuworries](https://github.com/Shashuworries)
- **LinkedIn:** [linkedin.com/in/shashank-770663370](https://www.linkedin.com/in/shashank-770663370/)
