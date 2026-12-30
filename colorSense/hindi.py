"""Turn the English response into Hindi. Every sentence color_cli can produce is covered."""
import re

import color_cli

COLOURS = {"black": "काला", "white": "सफ़ेद", "grey": "स्लेटी", "red": "लाल", "maroon": "मैरून",
           "pink": "गुलाबी", "orange": "नारंगी", "brown": "भूरा", "beige": "बेज", "yellow": "पीला",
           "olive": "ऑलिव", "green": "हरा", "teal": "फ़िरोज़ी", "blue": "नीला",
           "navy blue": "गहरा नीला (नेवी)", "purple": "बैंगनी"}
FIXED = {
    color_cli.UNREADABLE: "माफ़ कीजिए, तस्वीर पढ़ी नहीं गई। कृपया दोबारा फ़ोटो लें।",
    color_cli.TOO_DARK: "या तो चीज़ काली है या रोशनी बहुत कम है। रोशनी बढ़ाकर दोबारा कोशिश करें।",
    color_cli.DARK_ROOM: "रंग देखने के लिए रोशनी बहुत कम है। रोशनी बढ़ाकर दोबारा कोशिश करें।",
    color_cli.TOO_BRIGHT: "तस्वीर बहुत ज़्यादा चमकीली है। चीज़ सफ़ेद हो सकती है। सीधी रोशनी से हटकर दोबारा कोशिश करें।",
    color_cli.UNSURE: "कोई साफ़ रंग नहीं दिख रहा। चीज़ को कैमरे के पास लाकर दोबारा कोशिश करें।",
    color_cli.MIXED: "कोई एक मुख्य रंग नहीं है। चीज़ कई रंगों की हो सकती है। उसे पास लाकर देखें।",
}
PARTS = [
    (r"Mostly (.+), with some (.+)\.", "ज़्यादातर {0}, और थोड़ा {1}।"),
    (r"This looks mostly (.+)\.", "यह ज़्यादातर {0} लगता है।"),
    (r"This looks (.+)\.", "यह {0} लगता है।"),
    (r"Several colours: (.+)\.", "कई रंग: {0}।"),
    (r"Many colours, including (.+)\.", "बहुत से रंग, जैसे {0}।"),
    (r"It looks patterned\.", "इस पर डिज़ाइन लगता है।"),
    (r"There is glare, so try tilting the item to check\.", "चमक पड़ रही है, चीज़ को थोड़ा तिरछा करके देखें।"),
    (r"Low light, so I may be wrong\.", "रोशनी कम है, इसलिए मैं गलत हो सकता हूँ।"),
]


def colour(name):
    if name in COLOURS:
        return COLOURS[name]
    tone, _, base = name.partition(" ")
    return {"light": "हल्का ", "dark": "गहरा "}[tone] + COLOURS[base]


def names(text):
    return ", ".join(colour(n) for n in re.split(r", | and ", text))


def to_hindi(response):
    if response in FIXED:
        return FIXED[response]
    out = []
    for sentence in re.findall(r"[^.]+\.", response):
        for pattern, template in PARTS:
            found = re.fullmatch(pattern, sentence.strip())
            if found:
                out.append(template.format(*map(names, found.groups())))
                break
        else:
            return response          # never drop part of an answer
    return " ".join(out)
