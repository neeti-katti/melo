"""
Free-text mood -> audio-feature targets ("describe your vibe").

How it works (semantic kernel regression over mood anchors):
  1. ~45 hand-written mood ANCHORS, each a short description plus the audio
     feature targets (0-1, same MinMax scale as X_audio) and optional genre hints.
  2. A small static sentence-embedding model (model2vec, potion-base-8M, runs on
     numpy, fully offline once saved to data/models/) embeds the user's text and
     every anchor.
  3. Cosine similarity -> keep the top-k anchors -> softmax weights.
     Targets = weighted average per feature; genre hints = union of the top anchors.
So "rainy night drive" lands between "rainy day" and "late-night drive" even
though no anchor contains that exact phrase.

Hinglish: the embedding model is mostly English, so Hindi words written in Latin
script ("dil toot gaya", "kal exam hai") look like noise to it. Each anchor can
therefore carry extra Hinglish phrasings (HINGLISH below); an anchor's similarity
is the best match over its English description and its Hinglish ones.
Two guards keep this from creating false matches:
  - Hinglish phrasings only count when the text contains a real Hinglish content
    word (dil, udaas, padhai, masti...), so English and gibberish behave as before
  - grammar filler (hai, raha, kar, mein...) is stripped before matching

If the model can't be loaded, a keyword-overlap fallback keeps the demo working.
"""
from __future__ import annotations
from pathlib import Path
import re
import numpy as np

MODEL_DIR = Path("data/models/potion-base-8M")
MODEL_HUB = "minishlab/potion-base-8M"
TOP_K = 3
TEMP = 0.05         # softmax temperature over cosine similarities
MIN_SIM = 0.25      # below this the text is treated as "no clear mood" (calibrated on gibberish)

# (name, description, targets, genres)
ANCHORS: list[tuple[str, str, dict[str, float], list[str]]] = [
    # --- emotions -------------------------------------------------------------
    ("happy", "happy cheerful joyful good mood sunshine smiling",
     {"valence": 0.85, "energy": 0.65, "danceability": 0.65}, ["happy", "pop"]),
    ("euphoric", "euphoric ecstatic on top of the world hyped excited",
     {"valence": 0.85, "energy": 0.9, "danceability": 0.75}, ["dance", "edm"]),
    ("sad", "sad crying heartbroken depressed lonely tears",
     {"valence": 0.15, "energy": 0.3, "acousticness": 0.6}, ["sad", "singer-songwriter"]),
    ("heartbreak", "breakup heartbreak missing my ex lost love",
     {"valence": 0.2, "energy": 0.35, "acousticness": 0.5}, ["sad", "emo", "acoustic"]),
    ("melancholy", "melancholic nostalgic bittersweet wistful reminiscing memories",
     {"valence": 0.3, "energy": 0.4, "acousticness": 0.5}, ["indie", "singer-songwriter"]),
    ("angry", "angry furious rage mad frustrated scream",
     {"valence": 0.25, "energy": 0.95, "loudness": 0.9}, ["metal", "hardcore", "punk"]),
    ("anxious", "anxious stressed overwhelmed nervous overthinking",
     {"valence": 0.3, "energy": 0.35, "acousticness": 0.55}, ["ambient", "chill"]),
    ("calm", "calm peaceful relaxed serene tranquil unwind",
     {"energy": 0.2, "valence": 0.5, "acousticness": 0.7}, ["chill", "ambient", "acoustic"]),
    ("romantic", "romantic in love date night crush butterflies",
     {"valence": 0.6, "energy": 0.45, "danceability": 0.6}, ["r-n-b", "soul", "romance"]),
    ("confident", "confident boss main character powerful swagger",
     {"energy": 0.8, "danceability": 0.75, "speechiness": 0.2}, ["hip-hop", "pop"]),
    ("lonely", "alone isolated empty quiet night by myself",
     {"valence": 0.2, "energy": 0.25, "acousticness": 0.6}, ["sad", "indie"]),
    ("hopeful", "hopeful optimistic new beginnings uplifting inspired",
     {"valence": 0.7, "energy": 0.6}, ["indie-pop", "pop"]),
    ("dreamy", "dreamy hazy floating ethereal in the clouds",
     {"energy": 0.35, "acousticness": 0.45, "instrumentalness": 0.3}, ["indie", "ambient"]),
    ("dark", "dark moody brooding mysterious gloomy villain",
     {"valence": 0.15, "energy": 0.6, "acousticness": 0.2}, ["goth", "industrial", "dark"]),
    ("chaotic", "chaotic unhinged wild crazy feral",
     {"energy": 0.95, "valence": 0.5, "tempo": 0.8}, ["punk", "hardstyle"]),
    ("bored", "bored meh nothing to do lazy sunday",
     {"energy": 0.35, "valence": 0.5, "danceability": 0.55}, ["chill", "indie"]),
    ("tired", "tired sleepy exhausted drained low energy",
     {"energy": 0.15, "tempo": 0.3, "acousticness": 0.65}, ["sleep", "ambient"]),
    # --- activities -----------------------------------------------------------
    ("party", "party club dancing night out pregame pre drinks with friends hanging out with the boys celebration",
     {"valence": 0.75, "energy": 0.85, "danceability": 0.85}, ["party", "dance", "disco"]),
    ("workout", "workout gym running lifting cardio training pump",
     {"energy": 0.92, "tempo": 0.75, "loudness": 0.85}, ["edm", "hip-hop", "hardstyle"]),
    ("study", "study focus concentrate homework exam reading deep work",
     {"energy": 0.25, "instrumentalness": 0.6, "speechiness": 0.04}, ["study", "chill", "piano"]),
    ("coding", "coding programming late night hacking in the zone",
     {"energy": 0.45, "instrumentalness": 0.6, "speechiness": 0.04}, ["electronic", "chill", "idm"]),
    ("sleep", "sleep bedtime falling asleep lullaby",
     {"energy": 0.05, "acousticness": 0.85, "instrumentalness": 0.7}, ["sleep", "ambient", "piano"]),
    ("drive", "driving road trip highway car windows down",
     {"energy": 0.7, "valence": 0.6, "tempo": 0.6}, ["rock", "pop", "indie"]),
    ("night_drive", "late night drive city lights neon empty streets",
     {"energy": 0.55, "valence": 0.35, "acousticness": 0.15}, ["synth-pop", "electronic", "r-n-b"]),
    ("cooking", "cooking cleaning chores around the house sunday reset",
     {"energy": 0.6, "valence": 0.7, "danceability": 0.7}, ["funk", "soul", "pop"]),
    ("gaming", "playing video games console controller gamer boss fight",
     {"energy": 0.85, "instrumentalness": 0.5, "tempo": 0.7}, ["electronic", "dubstep", "drum-and-bass"]),
    ("meditation", "meditation yoga breathing mindfulness spa",
     {"energy": 0.05, "instrumentalness": 0.85, "acousticness": 0.8}, ["ambient", "new-age"]),
    ("shower", "shower singing at the top of my lungs karaoke",
     {"energy": 0.7, "valence": 0.75, "speechiness": 0.04}, ["pop", "rock"]),
    ("commute", "commute train bus walking to class headphones",
     {"energy": 0.55, "valence": 0.55}, ["indie", "pop"]),
    ("main_character", "walking like in a movie main character energy aesthetic",
     {"energy": 0.6, "valence": 0.6, "danceability": 0.6}, ["indie-pop", "pop"]),
    # --- settings / weather / time --------------------------------------------
    ("rainy", "rainy day rain on the window cozy grey weather",
     {"acousticness": 0.75, "energy": 0.25, "valence": 0.3}, ["acoustic", "sad", "piano"]),
    ("summer", "summer beach sunny vacation pool tropical",
     {"valence": 0.85, "energy": 0.75, "danceability": 0.8}, ["reggaeton", "dancehall", "pop"]),
    ("winter", "winter snow cold cozy blanket hot chocolate",
     {"acousticness": 0.7, "energy": 0.3, "valence": 0.45}, ["acoustic", "folk", "piano"]),
    ("autumn", "autumn fall leaves sweater weather",
     {"acousticness": 0.6, "energy": 0.35, "valence": 0.4}, ["folk", "indie"]),
    ("morning", "morning coffee waking up sunrise fresh start",
     {"energy": 0.45, "valence": 0.65, "acousticness": 0.55}, ["acoustic", "indie-pop"]),
    ("late_night", "3am late night can't sleep thinking too much",
     {"energy": 0.3, "valence": 0.25, "acousticness": 0.4}, ["r-n-b", "indie", "chill"]),
    ("cafe", "coffee shop cafe jazz bookstore aesthetic",
     {"acousticness": 0.75, "energy": 0.3, "instrumentalness": 0.4}, ["jazz", "acoustic", "bossanova"]),
    ("forest", "nature forest mountains hiking camping fireside",
     {"acousticness": 0.85, "energy": 0.35}, ["folk", "acoustic", "country"]),
    # --- sound descriptors ----------------------------------------------------
    ("loud", "loud heavy aggressive distorted guitars headbang mosh",
     {"energy": 0.95, "loudness": 0.9, "acousticness": 0.05}, ["metal", "hard-rock", "grunge"]),
    ("soft", "soft gentle quiet acoustic guitar mellow whisper",
     {"energy": 0.2, "acousticness": 0.85}, ["acoustic", "singer-songwriter", "folk"]),
    ("bass", "bass heavy 808 beat drop bangers",
     {"energy": 0.8, "danceability": 0.8, "acousticness": 0.05}, ["hip-hop", "trap", "dubstep"]),
    ("rap", "rap bars lyrics flow hip hop",
     {"speechiness": 0.35, "danceability": 0.75}, ["hip-hop"]),
    ("instrumental", "no lyrics instrumental just music background",
     {"instrumentalness": 0.85, "speechiness": 0.03}, ["ambient", "classical", "piano"]),
    ("retro", "retro 80s vintage old school throwback classics",
     {"energy": 0.65, "valence": 0.65}, ["synth-pop", "disco", "rock-n-roll"]),
    ("lofi", "lofi chill beats relaxing background",
     {"energy": 0.3, "instrumentalness": 0.6, "danceability": 0.6}, ["chill", "study"]),
]


# extra Hinglish phrasings per anchor (common words + how people actually say it)
HINGLISH: dict[str, list[str]] = {
    "sad": ["udaas dukhi dard rona aa raha mood off hai", "dil udaas hai sab bekaar lag raha"],
    "heartbreak": ["dil toot gaya dil tuta breakup ho gaya", "bewafa dhokha usne chhod diya ex ki yaad"],
    "melancholy": ["purani yaadein yaad aa rahi hai", "bachpan ki yaadein woh din nostalgia"],
    "lonely": ["akela hoon tanha koi nahi hai", "tanhai akelapan"],
    "anxious": ["tension hai pareshaan ghabrahat", "stress ho raha hai dimaag kharab"],
    "angry": ["gussa aa raha hai bahut gussa", "bhadaas nikalni hai dimaag garam"],
    "calm": ["sukoon chahiye shanti chain aaram", "relax karna hai thanda dimaag"],
    "tired": ["thak gaya thakaan bahut thaka hua", "thaki hui hoon energy nahi hai"],
    "sleep": ["neend aa rahi hai sona hai lori", "sone ka time aankh lag rahi"],
    "meditation": ["dhyan yoga pranayam", "mann shaant karna hai"],
    "dreamy": ["khwaab sapne khoya khoya", "sapno mein"],
    "romantic": ["pyaar ishq mohabbat crush pehla pyaar", "dil se romance date pe jaana"],
    "happy": ["khush hoon khushi accha din", "mast mood mazaa aa gaya"],
    "hopeful": ["umeed nayi shuruaat", "sab theek ho jayega"],
    "confident": ["swag attitude boss wali feeling", "dabangg full confidence"],
    "euphoric": ["bahut excited hoon full josh", "jeet gaye khushi se pagal"],
    "chaotic": ["pagalpan paagal hungama", "bawaal macha do"],
    "bored": ["bore ho raha hoon kuch karne ko nahi", "boring din timepass"],
    "party": ["party shuru masti time nachna hai dhamaal", "shaadi sangeet baraat dance"],
    "workout": ["gym jaana hai josh junoon kasrat", "beast mode bhai power chahiye"],
    "study": ["padhai karni hai exam ki taiyari", "padhna hai assignment boards revision"],
    "coding": ["coding kar raha hoon project submit karna hai", "raat bhar code likhna"],
    "drive": ["lambi drive road trip pe gaadi mein", "bike ride highway pe"],
    "night_drive": ["raat ko drive sheher ki roshni", "raat ki sadak khaali"],
    "late_night": ["raat ke 3 baje neend nahi aa rahi", "aadhi raat soch raha hoon"],
    "rainy": ["baarish barsaat monsoon", "chai aur baarish mausam suhana"],
    "summer": ["garmi ki chhutiyan vacation", "chhutti beach pe"],
    "winter": ["sardi thand kambal", "thandi raat garam chai"],
    "morning": ["subah ki chai good morning", "subah subah fresh"],
    "cooking": ["khana bana raha hoon kitchen mein", "ghar ka kaam safai"],
    "cafe": ["chai tapri coffee date", "cafe mein baithe"],
    "commute": ["local train metro mein college jaate hue", "office ja raha hoon bus mein"],
    "gaming": ["game khel raha hoon pubg bgmi", "gaming session"],
    "shower": ["bathroom singer nahaate hue gaana", "zor se gaana gaana"],
    "dark": ["villain wali feeling bura insaan", "andhera darr"],
    "main_character": ["hero wali feeling filmy", "apni movie ka hero"],
}


# grammar / filler words that carry no mood on their own
HINGLISH_FILLER = set("""hai hain hoon hu ho raha rahi rahe kar karna karni karte karo ka ki ke ko
mein main pe par se hua hui hue aa gaya gayi gaye yaar bahut bohot aaj kal abhi kuch bas wala wali
wale ek nahi na sab apni apna woh wo mujhe mera meri tum tu hum ye yeh jaana jana""".split())
# English words that also appear in the Hinglish phrasings (they must not open the gate)
_HINGLISH_ENGLISH = set("""mood off breakup ex nostalgia tension stress relax yoga crush romance date
swag attitude boss feeling full confidence excited bore boring party dance gym beast mode power exam
assignment boards revision coding project submit code road trip bike ride highway monsoon vacation
beach good morning fresh kitchen coffee cafe local train metro college office bus game pubg bgmi gaming
session bathroom singer villain hero filmy movie drive time energy""".split())


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


class MoodModel:
    def __init__(self, genres: list[str]):
        self.genres = set(genres)
        self.names = [a[0] for a in ANCHORS]
        self.model = None
        try:
            from model2vec import StaticModel
            src = str(MODEL_DIR) if MODEL_DIR.exists() else MODEL_HUB
            self.model = StaticModel.from_pretrained(src)
            english_words = {w for _, d, _, _ in ANCHORS for w in _words(d)} | _HINGLISH_ENGLISH
            self.A = self._embed([f"{n.replace('_', ' ')}: {d}" for n, d, _, _ in ANCHORS])
            h_texts, h_owner = [], []
            for i, (n, _, _, _) in enumerate(ANCHORS):
                for h in HINGLISH.get(n, []):
                    h_texts.append(" ".join(w for w in _words(h) if w not in HINGLISH_FILLER))
                    h_owner.append(i)
            self.H = self._embed(h_texts)
            self.h_owner = np.array(h_owner)
            # words that prove the text is Hinglish (open the gate)
            self.h_vocab = {w for h in HINGLISH.values() for t in h for w in _words(t)} \
                - HINGLISH_FILLER - english_words
        except Exception as e:  # offline + not cached, or package missing
            print(f"[mood] embedding model unavailable ({e}); using keyword fallback")

    def _embed(self, texts: list[str]) -> np.ndarray:
        E = np.asarray(self.model.encode(texts), dtype=np.float64)
        return E / np.linalg.norm(E, axis=1, keepdims=True).clip(min=1e-12)

    def _sims(self, text: str) -> np.ndarray:
        if self.model is not None:
            out = self.A @ self._embed([text])[0]
            words = _words(text)
            if self.h_vocab & set(words):              # it's Hinglish: also try those phrasings
                core = " ".join(w for w in words if w not in HINGLISH_FILLER) or text
                h = self.H @ self._embed([core])[0]
                np.maximum.at(out, self.h_owner, h)  # best of English / Hinglish phrasings
            return out
        words = set(re.findall(r"[a-z0-9']+", text.lower()))  # keyword fallback
        return np.array([len(words & set((d + " " + " ".join(HINGLISH.get(n, []))).split())) / 3
                         for n, d, _, _ in ANCHORS])

    def parse(self, text: str) -> dict:
        """text -> {targets, genres, matches:[{mood, weight}], confident}"""
        text = (text or "").strip()[:300]
        if not text:
            return {"targets": {}, "genres": [], "matches": [], "confident": False}
        sims = self._sims(text)
        top = np.argsort(-sims)[:TOP_K]
        if sims[top[0]] < MIN_SIM:
            return {"targets": {}, "genres": [], "matches": [], "confident": False}
        w = np.exp((sims[top] - sims[top].max()) / TEMP)
        w /= w.sum()
        acc: dict[str, list[float]] = {}
        genres: list[str] = []
        for wi, i in zip(w, top):
            if wi < 0.1:
                continue
            for f, v in ANCHORS[i][2].items():
                a = acc.setdefault(f, [0.0, 0.0]); a[0] += wi * v; a[1] += wi
            genres += [g for g in ANCHORS[i][3] if g in self.genres]
        # genres named literally in the text ("jazz", "k-pop", "lofi") count too
        low = text.lower()
        genres += [g for g in self.genres if re.search(rf"\b{re.escape(g)}\b", low)]
        return {
            "targets": {f: round(float(s / n), 3) for f, (s, n) in acc.items()},
            "genres": sorted(set(genres)),
            "matches": [{"mood": self.names[i].replace("_", " "), "weight": round(float(wi), 2)}
                        for wi, i in zip(w, top) if wi >= 0.1],
            "confident": True,
        }


if __name__ == "__main__":
    import pandas as pd
    g = pd.read_parquet("data/processed/tracks_final.parquet", columns=["track_genre"]).track_genre.unique()
    mm = MoodModel(list(g))
    for t in ["rainy night drive", "need to lock in for my exam tomorrow",
              "just got dumped lol", "pregame with the boys", "sunday morning pancakes",
              "villain arc", "asdfgh", "some jazz while i cook"]:
        r = mm.parse(t)
        print(f"{t!r:<45} -> {r['matches']}  {r['targets']}  {r['genres']}")
