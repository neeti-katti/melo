# Melo at the expo: setup, demo script, judge Q&A

## The day before

- [ ] Charge the laptop. Bring the charger and a phone that can run a hotspot.
- [ ] Run `.\expo.ps1` once at home. When Windows Firewall asks about Python, allow **Private networks** only.
- [ ] Open melo on your own phone using the phone address `expo.ps1` prints. If this works at home, it will work at the venue on any Wi-Fi that lets devices see each other.
- [ ] Log in as `melo_demo` (password in `expo/demo_accounts.local.txt`) and check the stash has 3 mixes.
- [ ] Run `.\.venv\Scripts\python.exe src\seed_demo.py` if any demo account is missing. It is safe to run again.
- [ ] Open `report/Melo-Report.pdf` in a second window, on the results pages (section 6).

## At the booth (5 minutes before)

1. Connect the laptop to the venue Wi-Fi **or** turn on your phone's hotspot and connect the laptop to it.
2. In the project folder: `.\expo.ps1`. Wait about 15 s; the browser opens on the splash screen.
3. Note the phone address `expo.ps1` prints (e.g. `192.168.x.x:8000`) and open it on your phone to confirm.
4. Turn the speaker icon on (top-right) for the 8-bit sounds.

**If phones can't connect:** many event Wi-Fi networks block devices from seeing each other. Switch the laptop to your phone's hotspot and restart `.\expo.ps1`; visitors join the hotspot, then scan.

**If something breaks:** close the terminal (Ctrl+C) and run `.\expo.ps1` again. Accounts and mixes are saved, so nothing is lost.

## The 3-minute demo

| Time | Do | Say |
|---|---|---|
| 0:00 | Splash screen. Click the cat. | "This is Melo. You tell it the vibe in your own words, and it finds the songs." |
| 0:15 | Press start, log in as `melo_demo` (or let the visitor sign up on their phone). | "Everyone gets an account, so their mixes are saved and they can compare tastes." |
| 0:30 | Mode page: **fresh finds**. | "Two modes: only your artists, or new artists on the same vibe." |
| 0:40 | Pick 2 of the visitor's favourite artists. Type their vibe (ask them!). | "It reads the meaning, not keywords. Watch it read the vibe live." Point at the mood chips and bars. |
| 1:00 | Drag freshness to ~0.6. Brew. | "Freshness controls how far it drifts: about 60% x the dial comes from neighbouring genres." |
| 1:15 | Point at a song's reason line. | "Every song says why: which of your artists it sounds like, and whether it's your lane or a fresh one." |
| 1:25 | Have the visitor **♥ two songs they like and ✕ one they don't.** | "Now it learns. Watch: new songs slide in, and it tells you what it learned, like 'more acoustic, slower'." |
| 1:30 | Mix again in **only my artists** with one artist + a contrasting vibe. | "Same artist, different vibe, different songs from their catalogue." |
| 2:00 | **People**, open `ivy_indie`, then **compare tastes**. | "Profiles show your taste radar. Compare gives a match score and why, plus songs to swap." |
| 2:30 | Open the report on section 6. | "We tested it honestly: genre labels hidden from the model, an independent mood judge, held-out users." |

Good vibes to type: `rainy night drive`, `just got dumped lol`, `locking in for exams`, `deadlift PR day`, `sunday morning coffee`, `villain arc`.
Hinglish works too: `dil toot gaya`, `baarish aur chai`, `padhai ka mood`, `shaadi mein nachna hai`, `neend nahi aa rahi`.

## Judge Q&A cheat sheet

**What's the AI/ML here?**
Semantic text embeddings (model2vec) to read the vibe; content-based hybrid scoring (audio features + TF-IDF + artist genre profiles); MMR diversity re-ranking; K-Means taste archetypes; PCA → UMAP taste map; a gradient-boosted mood classifier as an independent evaluator.

**How do you know it works?** (numbers from `report/Melo-Report.pdf`)
- Core engine, genre labels hidden, 400 held-out users: hybrid **19× better than random**; diversity version 13× with more artists per list. 95% confidence intervals don't overlap.
- Vibe text: **80%** of 60 everyday phrases land on the intended mood (chance 20%); 8/10 gibberish rejected.
- Mood judge (trained on human mood tags, never sees our targets): **70%** balanced accuracy (chance 20%).
- Fresh finds: **~1.5× more on-vibe** than "popular in your genre" and random; new-lane share 0 → 60% and serendipity 0 → 17.5% as the dial rises, vibe holds.
- Learning from hearts: 2 hearts + 1 skip per round **roughly doubles** the playlist's match to what the listener really wants (23% → 45% after 3 rounds; no learning stays at 23%).
- Only my artists: beats the artist's most popular songs **68%** of the time. Modest, because one artist's catalogue limits the options. Re-tuning on separate artists changed nothing.

**Why not the Spotify API?** Spotify removed audio-feature access for new apps in late 2024, so we merged two public datasets: 1.27M rows → 457,633 clean tracks, 51,311 artists.

**Isn't 100% suspicious?** Yes, which is why we don't use it. With genre tags allowed the model reads the answer off the label, so the headline test hides genre from every model.

**How are passwords stored?** bcrypt hashes. The session cookie is HttpOnly and only its SHA-256 hash is stored. 5 wrong passwords → 5-minute lockout.

**How does it learn from hearts?** Rocchio relevance feedback: the target sound moves 70% toward the average of the hearted songs and 30% away from skipped ones; a "sounds like what you hearted" signal joins the score; hearted artists pull the scene. Hearted songs stay pinned, skipped ones never come back.

**What would you do next?** A real listener study at the expo, collaborative "people like you" picks from the accounts' hearts, audio previews.

**Weaknesses?** Proxy labels instead of real listeners; keyword traps ("passing my *exams*" reads as study); "happy" has only 369 labelled tracks; genre labels are noisy.

## Demo accounts

`melo_demo` (presenter), `ivy_indie`, `max_metal`, `bolly_beats`, `kai_kpop`, `lofi_luna`. Passwords: `expo/demo_accounts.local.txt` (local only, don't share).
