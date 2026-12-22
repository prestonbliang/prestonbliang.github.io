# Westview Hack Club website

The club site at **[westviewhackclub.me](https://westviewhackclub.me)**: a story of a seed growing into a forest, told in full-screen scenes that move as you scroll, with the club's workshops, current Hack Club programs and hackathons, perks, and how to join.

It's a plain static site (HTML, one JavaScript library, two data files), hosted free on GitHub Pages.

## Adding or changing a workshop

Workshops live in **`workshops.json`**. To edit it, open the file on GitHub, click the pencil icon, make your change, and click **Commit changes**. The site updates within a minute or two.

```json
{
  "updated": "2027-01-04",
  "workshops": [
    {
      "id": "arduino-1",
      "title": "Intro to Arduino",
      "date": "2027-01-06",
      "time": "Lunch",
      "room": "G112",
      "about": "Wire up an LED and make it blink. Bring a laptop if you have one."
    }
  ]
}
```

- `date` must be `YYYY-MM-DD`. Past workshops hide themselves, so you never have to delete old ones (but you can).
- `time` and `room` can be left as `"Lunch"` and `"G112"`.
- `id` just has to be different for each workshop.
- Keep the commas and quotes exactly like the example. If the site stops showing workshops after an edit, a missing comma is the usual culprit.

## Hack Club programs and hackathons (automatic)

`programs.json` is refreshed every week by a GitHub Action (`.github/workflows/update-programs.yml`), which runs `scripts/update_programs.py`. It reads Hack Club's events feed and the hackathons list, drops ended programs, and commits the new file. If either source is down that week, it keeps the old list.

To run it right away: **Actions** tab → **Update Hack Club programs** → **Run workflow**.

## Meeting details and contact

Meeting time, room and the contact email are written in `index.html`. Search for `G112`, `Wednesdays` or `prestonbliang@gmail.com` to change them.

## Hosting setup (one time)

1. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, folder `/ (root)`. Save.
2. **Custom domain**: the `CNAME` file already says `westviewhackclub.me`. In **Settings → Pages**, confirm the custom domain shows `westviewhackclub.me`, then tick **Enforce HTTPS** once it lets you.
3. **Namecheap → Domain List → westviewhackclub.me → Manage → Advanced DNS**. Remove the default parking records, then add:

   | Type | Host | Value |
   |---|---|---|
   | A Record | `@` | `185.199.108.153` |
   | A Record | `@` | `185.199.109.153` |
   | A Record | `@` | `185.199.110.153` |
   | A Record | `@` | `185.199.111.153` |
   | CNAME Record | `www` | `YOUR-GITHUB-USERNAME.github.io.` |

DNS changes usually take effect within an hour.

## Program pictures

Each program and hackathon card shows its official picture behind it. The weekly
GitHub Action saves them in `img/programs/` and `img/hackathons/`:

- programs: the card art from Hack Club's events API, or else the program site's share
  image, or else its logo;
- hackathons: the banner or logo from hackathons.hackclub.com.

To fetch them right away instead of waiting for Monday, open the repository's
**Actions** tab, pick **Update Hack Club programs**, and press **Run workflow**.
If a picture can't be fetched, the card simply shows without one.

## Scene pictures

The full-screen scenes (seed, sprout, roots, branches, bloom, the lone tree, the forest)
were made for the site with Higgsfield and live in `img/scenes/`. The repo starts with
smaller copies. To swap in the full-size originals, open **Actions**, pick
**Fetch full-size scenes**, and press **Run workflow**. It reads the links in
`scripts/scenes.json`, so if you ever replace a scene, change its link there and push.

## Scroll film

The background is one continuous camera move made of Higgsfield clips, each starting on one
scene and ending on the next. Scrolling plays it forward and back.
`scripts/clips.json` has one entry per chapter of the page, in order. An entry is a clip's
address, or a list of addresses: those clips play back to back, faster, so the chapter still
lasts one clip. When the file changes, the **Build scroll film** Action downloads the clips,
joins them and saves the film as pictures, 24 per second, four side by side in each file:
`frames/d/` (computers) and `frames/m/` (phones). It also writes the number of pictures into
`index.html`. You can run it from the Actions tab too.

After that, the same Action makes the sharp 1080p pictures in `frames/h/`: eight machines each
run an eighth of the film through the Real-ESRGAN upscaler (`scripts/build_hd.py`), which takes
about half an hour. Big screens load these only around where you are scrolling and show them
once the scroll settles; until they exist, the site uses `frames/d/`.

The film build also smooths any join where two clips don't quite meet (`scripts/smooth_joins.py`),
and works out depth and camera motion for every picture (`scripts/build_scene_data.py`, writing
`frames/z/` and `frames/track.json`). The page uses the depth to put each chapter's headline behind
things in the scene (the hands, the sprout, the canopy, the hill), and the camera motion to carry the
words and pieces of each chapter along with the camera.

## The page

Each chapter in `index.html` is a tall empty section you scroll through; what you see lives in a fixed
layer for that chapter, faded in and moved by the film. Headline layouts are in `SAY` and chapter
settings (how much of the clip plays while the words are up, whether the headline sits behind things,
how strongly it follows the camera) are in `CH`, both near the top of the film script.

`scripts/build_motion.py` measures how everything moves from each picture to the next (`frames/v/`
and `frames/motion.json`). The page moves both pictures along that motion to draw any moment in
between, so the film stays smooth however slowly you scroll. Add `?debug` to the address to see
frame rate and loading numbers.
