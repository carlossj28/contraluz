<p align="center">
  <img src="docs/portada-en.jpg" width="100%" alt="Contraluz. You have thousands of photos. How many would you miss? On two strips of film, the sunset, the balloons and the cat are circled in yellow; the receipt, the chat and the car park are crossed out in red.">
</p>

<p align="center">
  <b>The app that learns which photos you love and points out the ones you don't need.</b><br>
  On your Mac, free, without uploading a single photo.
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#how-often-it-gets-it-right">How accurate it is</a> ·
  <a href="#your-photos-stay-home">Privacy</a> ·
  <a href="#quick-questions">Questions</a> ·
  <a href="README.md">Español</a>
</p>

People used to pick their best shots like this: hold the negatives up to the light, take a grease pencil, circle the keepers and cross out the rest.

**Contraluz is that pencil, except it learns.** (The name is Spanish for “against the light”.)

> [!NOTE]
> The app itself is only in Spanish for now. You vote with the arrow keys, and [translations are welcome](#lend-a-hand).

## Your camera roll, right now

A sunset. A supermarket receipt. Your cat. Parking space 131. A screenshot of a chat. The same receipt, in focus this time.

Your best photos are in there, buried under things you photographed to remember something you have since forgotten. Sorting it by hand would take weeks, which is why nobody does it.

With Contraluz it takes two keys: **← out, → keep**. It learns while you vote. Soon it starts getting there before you do.

<p align="center">
  <img src="docs/votar.gif" width="100%" alt="The app shows a photo, says whether it would keep or discard it and why, and moves on to the next one with each vote."><br>
  <sub>The real app, with a photo library made up for the demo.</sub>
</p>

## What it does for you

**It sniffs out junk from the very first photo.** It ships with a filter for receipts, papers, screenshots and screens that works before you cast a single vote. Choose “Descartes propuestos” (suggested discards) and there they are, one after another.

**It learns your taste, not the internet's.** Your model starts blank and listens only to you. If you adore crooked sunsets and never need another plate of paella, that is what it learns.

**It knows who is in the picture.** It uses the faces Photos has already grouped. A so-so photo of your grandmother is not the same as a so-so photo of a wall socket.

**Tell it, and it listens.** Write “Quiero guardar mi viaje a Islandia en 2019” (I want to keep my 2019 trip to Iceland) and it becomes a rule that outranks the model.

**It would rather hesitate than blunder.** Anything it isn't sure about goes to “review”. And it always tells you why it suggests what it suggests.

**It never deletes anything. Ever.** There isn't one line of code that deletes, moves or edits your photos. Contraluz points; you do the deleting, in Photos.

## How often it gets it right

No “revolutionary AI” here. Just grades. Every prediction is written down **before** you vote, so it can't cheat, and the “Aciertos” page shows how it scores on your own photos.

This is how it scored in the library where it was born:

| 9 out of 10 | 3 out of 10 | 2 out of 231 |
| :---: | :---: | :---: |
| times it is right, when it dares to give an opinion | times it prefers to say “I don't know” | photos set aside by the junk filter were keepers |

The small print, in large print: that is one library of 24,131 photos, one person's votes, that person's rules and every extra installed. Yours may do worse. That is why it shows you its grades.

<details>
<summary><b>All the numbers, including the ugly ones</b></summary>

<br>

**Full app**, with every extra and that person's rules: 63% right, 31% unsure, 6% wrong. In 2,125 photos it wrongly suggested discarding 24.

**Model only**, without extras or rules, by number of votes. Average of four random splits; a single one at 500 votes:

| Votes | Right | Unsure | Wrong | Suggested discards | Of those, wrong | Test photos |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 | 13% | 83% | 4% | 0 | 0 | 1,016 |
| 100 | 27% | 68% | 5% | 82 | 2.8 | 998 |
| 150 | 35% | 60% | 6% | 134 | 2.8 | 981 |
| 200 | 48% | 45% | 7% | 258 | 6.2 | 959 |
| 300 | 48% | 44% | 7% | 256 | 4.2 | 905 |
| 500 | 60% | 30% | 9% | 343 | 11 | 858 |

**Junk filter:** out of 2,123 voted photos it had not seen in training, it flagged 231, and only 2 were keepers. It caught 87% of the papers, screenshots and screens. It has not been measured on memes, drawings or other people's libraries.

**Other limits:**

- Without Gemma, “on their own” rules never discard; they leave the photo in “review”. In 7% of the photos where the detectors saw one person, Gemma saw someone else.
- “Without me” rules need at least 20 photos of you, named in Photos. With 20, it misses you in 2% of the photos you are in.

</details>

## Install

You need a Mac with Apple Silicon (M1 or later), macOS 14 or later and [Python 3.12 or later](https://www.python.org/downloads/macos/). It takes 0.5 GB, plus about 3 GB per 10,000 photos.

Open Terminal and paste these one at a time. The first installs Apple's command line tools; if you already have them, it says so and you carry on.

```bash
xcode-select --install
```

```bash
git clone https://github.com/carlossj28/contraluz.git && cd contraluz && zsh instalar.command
```

```bash
zsh "Abrir Contraluz.command"
```

It opens in your browser. Click **Conectar con Fotos** (connect to Photos), accept the permission and start voting.

<details>
<summary><b>Opening it again, closing it and other hiccups</b></summary>

<br>

- **Another day:** open “Abrir Contraluz.command” from Finder. If macOS blocks it because it came from the internet, repeat the last command from the `contraluz` folder.
- **To close it:** close the Terminal window.
- **If the port is taken:** `CONTRALUZ_PUERTO=52700 zsh "Abrir Contraluz.command"`.
- **To remove it:** delete the `contraluz` folder. Everything is inside.

Tested on an M4 with macOS 27. If something breaks on yours, [tell us](https://github.com/carlossj28/contraluz/issues).

</details>

## Start here

1. **Junk first.** “Descartes propuestos” already has a first pass waiting for you.
2. **Vote on 60 photos.** ← or →, and ↓ if you're not sure. The first ones come at random, so it gets to know your whole library and not just your last trip.
3. **Let it get ahead of you.** At 60 votes, with at least 20 each way, it starts giving its opinion. At 200 it commits on more than half of the photos.
4. **Go through its suggestions and delete what you don't need in Photos.** Every photo shows its date and time so you can find it.

## Your photos stay home

Your whole life is in your camera roll. It has no business on another company's server.

- **Everything is computed on your Mac.** No cloud, no account, no analytics. You only need the internet to install it, and to download the extras if you want them.
- **The page only exists on your Mac.** It lives at `127.0.0.1` and rejects requests from other sites.
- **It reads the bare minimum.** The photo list, date, place, a thumbnail and the people groups. Hidden photos are left out, and photos stored only in iCloud are not downloaded.
- **Forgetting is easy.** What it knows about you is in the `datos/` folder. Delete it and nothing is left.

> [!WARNING]
> Don't share `datos/` or the file from “Exportar JSON”. They hold names, votes and comments. `datos/` also stores thumbnails, faces, places and the print of every photo.

## Quick questions

**Could it delete something by accident?** No. macOS has no “read-only” permission for Photos, so it asks for full access, but there is no code that changes anything. It's all here for you to check.

**Do I have to vote on all of them?** No. Vote until you trust it, then look only at what it suggests discarding.

**Does it work with my iPhone photos?** Yes, if they are in the Photos app on your Mac. It doesn't work with Google Photos.

**Where does the junk filter come from?** From 1,221 photos with no people in them, from one real library. Only what was learned is here, not the photos, with noise added to protect each one (differential privacy). You can pause it, and it turns itself off if it gets yours wrong.

**Does it handle videos?** No.

## Under the hood

1. Apple Vision sums up each photo in 768 numbers, its feature print.
2. A Gaussian process learns from your votes using that print, the people and the trips.
3. The thresholds come from your votes too: it only suggests discarding where it was wrong at most 4% of the time on photos it had not seen.
4. Your rules override the model.
5. A logistic regression learns from the same votes, only for comparison.

It needs 20 yes and 20 no votes before it gives an opinion, each with photos from five different moments. People groups are read from the Photos database, opened read-only, because Apple offers no other way. A new macOS version may break that part; the rest keeps working.

Want more? There are extras you download separately. [MODELOS.md](MODELOS.md) (in Spanish) explains how, with their licences.

| Extra | What it adds |
| --- | --- |
| YuNet and SFace | “Without me” rules, and suggesting who is in a photo when Photos doesn't know |
| Gemma | Tags such as “food” or “pet”, free-form comments, and confirming that someone is on their own |
| Qwen | Turning any sentence into a rule. Without it you get a draft to complete by hand |

## Lend a hand

- **Try it and [share its grades](https://github.com/carlossj28/contraluz/issues) on your library.** Percentages only, no photos or names. It is what the project needs most.
- **Translate it.** The text lives in `app/`.
- **Get your hands dirty.** The server, the model and the page are in `app/`; the parts that talk to Photos and Apple Vision, in `ayudantes/`; training your own junk filter, in `herramientas/`.

The tests use a made-up library and never read `datos/`:

```bash
.venv/bin/python pruebas/todas.py
```

And before you publish a change, this checks that nothing personal slips through:

```bash
python3 herramientas/repaso.py
```

**Did it rescue a sunset for you? Leave a star ⭐** and pass it on to that person with 40,000 unsorted photos.

## Licence

[MIT](LICENSE): use it, change it, share it. Third-party models, libraries and data have their own licences, listed in [MODELOS.md](MODELOS.md).
