# Westview Hack Club website

The club site at **[westviewhackclub.me](https://westviewhackclub.me)**: a 3D tree that grows as you scroll, with the club's workshops, current Hack Club programs and hackathons, perks, and how to join.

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
