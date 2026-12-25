# Keep the tub full

When you watch something online, the internet is the tap and watching is the plug hole. While there's water in the tub, the film plays. Run it dry and it stops. So every two seconds the player has to choose: a sharp picture that fills slowly, or a blurry one that fills fast. This plays the same film over 16 real drives with a phone, and counts how often four ways of choosing leave you staring at a frozen screen.

![A rubber duck floats in a bathtub filled by a tap. The water runs out and the film on the television stops, then a cleverer way of choosing keeps the tub nearly full](docs/images/tub.webp)

**Try it:** download [`bath/index.html`](bath/index.html) and open it. Nothing to install, and it works with the internet off.

With six people sharing one phone's internet, over all 16 drives:

| Way of choosing | Stops an hour | Sharp picture | Changes of picture a minute |
| --- | ---: | ---: | ---: |
| Always sharp | 193 | 100% | 0 |
| Watch the tap: go by the last five downloads | 35 | 51% | 3.5 |
| Watch the water: go by how full the tub is | 49 | 71% | 2.1 |
| Think five ahead: try all 243 plans for the next five pieces | 32 | 60% | 3.0 |

Thinking ahead stops about as rarely as watching the tap, and shows more of the film sharp. Watching the water shows the most sharp picture and changes least, and pays for it in stops.

## And a real film you can break

![A film playing in a yellow television, stopped because one piece is late, with every request the player made listed below](docs/images/break-the-film.webp)

The second part is a real player showing a real film: 24 seconds of Big Buck Bunny, cut into two-second pieces in three sizes. You make one piece go missing or turn up late, and see every request the player makes, what it does about it, and whether the result is good enough to put out.

| What goes wrong | Requests | What happened |
| --- | ---: | --- |
| Nothing | 14 | Played straight through |
| One piece missing once | 17 | The player took a blurrier piece instead, and nobody watching would have noticed |
| One piece 5.5 seconds late | 14 | The film stopped for about 3.6 seconds, then carried on |
| One piece gone for good | 9 | It never reached the end, and the checks say no |

Those are recordings of a real browser on one computer, kept in [`evidence/runs`](evidence/runs).

## Run it

You need Python 3.12 or newer and FFmpeg.

```sh
python -m playbacklab.validate
python -m playbacklab.server
```

Then open http://127.0.0.1:8794 in Chrome or Edge. The film, the player and the fonts are all in here, so it needs no account and no internet. The bathtub is at `/tub`.

To play the drives again from the command line, and pack the page:

```sh
python -m bath.tub
node bath/build.mjs
```

## Good to know

<details>
<summary>What's real and what isn't</summary>

The speeds are real: one reading a second from a phone on a 5G plan in Ireland, nearly eight hours of driving in late 2019 and early 2020. The sizes of the pieces are real too, taken from the film files in this project, and the 24 seconds repeat until the drive is over.

The watching is pretend. Nobody sat in the car with this film on. Sharing splits the speed evenly, which phones only roughly do, and asking for a piece costs a tenth of a second.

One person on that phone hardly ever sees a stop, whichever way they choose: 5 an hour for always sharp, about 2 for the rest. That's why the page lets you add people.

</details>

<details>
<summary>How thinking ahead was set up</summary>

It gives each plan points for a sharp picture, takes points off for changing size and for every second the film would stop, and adds a little for water left at the end. It guesses the speed from the last five downloads, then lowers the guess by however wrong its recent guesses have been.

What a stop costs, what leftover water is worth and how far it can lower the guess were picked by trying a few values on eight of the drives. On the other eight, with six people, it stopped 26 times an hour and watching the tap stopped 32.

The two simpler ways weren't tuned. Watching the water could probably be made to stop less by holding out for more water before going sharp.

</details>

<details>
<summary>How the film is checked before it plays</summary>

412 checks take every piece apart: it starts on a whole picture, it's as long as it says, the three sizes cut at the same instant, the speeds on the label are true, and it opens in a second program. Eleven copies are broken on purpose (a missing piece, a damaged one, the wrong size, a cut in the wrong place) to make sure the checks notice.

</details>

<details>
<summary>What it doesn't cover</summary>

One short film, one kind of streaming (HLS, not live), and Chrome-type browsers on a computer. No copy protection, no phones or televisions, no real network between the player and the film. The server is for one person on their own machine.

</details>

[How it's built](docs/architecture.md), [running it and sorting out problems](docs/runbook.md), [where the film and speeds came from](docs/source-notes.md)

## Checking it

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m unittest discover -s tests -v
python scripts/check_mutations.py
node --test bath/tub.test.js
python scripts/capture_browser.py --record    # with the server running
python scripts/check_provenance.py
```

The bathtub is written twice, in Python and in the page's JavaScript, and a test makes both play all 16 drives with one to ten people and compares every stop, change and piece. The browser check plays the film four times at normal speed, breaks it three ways, and works out each verdict again from the notes it saved.

## Licences

- Code: [MIT](LICENSE).
- Film, its pieces and every picture of it: [CC BY 3.0](licenses/CC-BY-3.0.txt), **(c) copyright 2008, Blender Foundation / www.bigbuckbunny.org**. What was changed is in [`media/NOTICE.txt`](media/NOTICE.txt).
- Speeds in [`bath/drives`](bath/drives): [GPL-3.0](bath/drives/LICENSE), from Raca, Leahy, Sreenan and Quinlan, "Beyond Throughput, The Next Generation: a 5G Dataset with Channel and Context Metrics" (2020). Only the download speed was kept. They're packed into `bath/index.html`, so pass that file on under GPL-3.0.
- [hls.js](https://github.com/video-dev/hls.js) 1.7.4: [Apache-2.0](licenses/hls.js-Apache-2.0.txt). Fonts: Chewy (Apache-2.0) and DM Sans (OFL), with their licences beside them.
