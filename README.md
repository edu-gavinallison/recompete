# Recompete

Find government contracts before they come up for bid again.

Recompete puts two public datasets side by side on your own computer: every
active notice on SAM.gov, and the federal contracts on USAspending.gov that are
about to expire. No account or API key is needed.

![The Overview screen: open bids that fit, contracts ending in the next 12 months by month, and the agencies that pay for this work](docs/overview.png)

*The Overview for a made-up fire safety company, with public data from December
24, 2026.*

**Status:** early development.

## Get started

You need:

- [Git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/) and
  [Node](https://nodejs.org/) 22 or newer
- About 1.5 GB of free disk space while it downloads, and about 700 MB after

Run these one at a time. They work on Mac, Linux and Windows:

    git clone https://github.com/edu-gavinallison/recompete.git
    cd recompete/web
    npm ci
    npm run build
    cd ..
    uv run recompete

Your browser opens at http://localhost:8484. Choose **Download the data** to start the
first download, then set up your company.

- **To stop it:** press Ctrl+C in the terminal.
- **To open it again:** run `uv run recompete` in the `recompete` folder.
- **To refresh the data:** click "Updated" in the app, then **Update data**, or run
  `uv run recompete sync`. It never updates on its own.
- **To get a newer version:** run `git pull`, then repeat the steps
  above from `cd recompete/web`.

Your data and company profile are in one file, `recompete.db`. To start over,
stop Recompete and delete the file.

| System | Folder |
|---|---|
| Mac | `~/Library/Application Support/recompete` |
| Linux | `~/.local/share/recompete` |
| Windows | `%LOCALAPPDATA%\recompete` |

### If something goes wrong

- **"Port 8484 is already in use":** Recompete may already be running, so try
  http://localhost:8484. To use another port, run `uv run recompete --port 8485`.
- **The page only says "Not Found":** the web app isn't built yet. Run
  `npm ci` and `npm run build` in the `web` folder.
- **A download fails:** what arrived is kept. Try **Update data** again later.
  The government sites are sometimes down or turn away busy connections.

### Settings

| Setting | What it does |
|---|---|
| `--port 8485` | Uses another port |
| `--db other.db` or `RECOMPETE_DB` | Uses another database file, such as one for testing |
| `--no-browser` | Doesn't open a browser window |
| `OLLAMA_HOST` | Where Ollama runs, if not on this computer's usual port |
| `ANTHROPIC_API_KEY` | A Claude key, if you don't sign in with `ant` |

Put `--port`, `--db` and `--no-browser` right after `recompete`, before `sync`.

## What it covers

- **SAM.gov notices:** everything in the daily public file.
- **USAspending contracts:** service contracts worth $25,000 or more that
  ended in the last 90 days or end in the next year, for every federal agency.
  That's about 170,000 contracts. The first download takes around 30 minutes,
  and you can use the app meanwhile. Later updates fetch only what changed, with
  a full download every 30 days. `uv run recompete sync --full` forces one.

**Not every one will be put out for bid.** About two thirds are orders and calls
under a larger contract or agreement. The next one often goes to a company that
already holds it, with no notice on SAM.gov. The app says so on each of these
records.

The contracts include construction and building repair, about one in eight. A
contract's value is what the agency has committed so far, which can be less than
its full worth.

End dates are the latest published ones. Option years that haven't been used yet
can push them back. The Department of Defense, with about four in ten of these
contracts, publishes changes 90 days late, so one of its contracts may already be
extended. The app says so on each. Check a contract's record before planning
around its date.

## Your company

Tell Recompete what you do and it finds the notices and contracts that fit. Give
it your website, a PDF or Word file, or a few sentences, or fill in the form
yourself. You review the draft before it's used and can change it at any time.

If you already hold government contracts, **Find our contracts** suggests phrases
and industries from them. Contract records often use different words than a
company's website does. You choose which ones to add. You can also use those
contracts as examples for AI to grade by.

A website often leaves work out, so the form also asks **Would you bid on these?**
about a few real contracts, no AI needed. Most fit by industry alone. Others are
in industries you haven't listed, but where companies that do your work also hold
contracts. If you say yes to one of those, you can add its industry.

If you don't, or they aren't enough, **Look for words** gathers the words used by
contracts in your industries and has an AI model pick the ones that mean your
work. The model reads the list, not the contracts, and you choose which to add.
Words from contract records count only within your industries.

Matching uses plain rules, and every record says why it fits:

- **Strong:** your words in the title, and your industry.
- **Good:** your words in the title, or your industry plus your words in the text.
- **Possible:** your industry only, or several of your words in the text of a
  record with no industry.

If you like, **Grade with AI** on the Recompetes screen has Claude read what each
contract that fits is for and grade the work from 0 to 100. It compares them with
your examples and answers, if you gave any. The grade then decides
the level (strong from 70, good from 50) and the order. New and changed contracts
keep the level the rules gave them until you grade again.

A few kinds of work go by several names. "Janitorial" also finds custodial, and
"trash" finds refuse and solid waste. The full list is in
[synonyms.py](src/recompete/matching/synonyms.py), and additions are welcome.

Most notices leave the place of work blank. When you choose states, Recompete
reads the notice's text instead:

- **It says the work is elsewhere:** left out.
- **It only mentions other states:** possible at most.
- **It never says:** good at most, and labelled.

Open notices reserved for a kind of business you aren't are left out. Contract
records don't say who they were reserved for, so check each recompete.

## Finding the replacement notice

Recompete links an expiring contract to notices on SAM.gov that name it or may
replace it. SAM.gov keeps many notices listed after their deadline, so each link
says whether the notice has closed.
No public record says which notice replaces which contract, so there are two
kinds of link, and each shows its reasons:

- **Named:** the notice gives the contract's number.
- **Likely:** the notice and contract share a type of work, telling words, and
  dates and places that don't conflict. They come from the same buying office,
  or from the same department when nearly all the words match. An office and its
  site can be in different states, so when the wording is nearly the same, a
  different state is shown and not treated as a conflict.

On the data of 24 December 2026 there were 362 links, 302 of them likely. In
just over half, the notice had already closed. Some of the named ones aren't
replacements: 26 are justifications, special notices and the like.

Two checks of the likely ones, both rough. The rules were adjusted on this same
data, so expect somewhat worse results on new data.

- **How often they're right:** Claude, an AI model, read the published text of 45
  picked at random. 28 looked right, 4 looked wrong, and 13 couldn't be settled.
  A later rule removed 2 of the 4. No person has checked them.
- **How many they miss:** open and early notices named a contract 34 times. With
  the number hidden, the rules found the right contract 7 times, never picked a
  wrong one, and proposed nothing the other 27 times.

So no link doesn't mean no replacement is out, and a likely link is a lead to
check. Construction, building maintenance and repair (service codes Y and Z),
their design (C), one-off ship repairs, single voyages and goods are never linked
as likely.

## AI, if you want it

AI is used in three places: writing the draft from a website, file or description,
picking words from contract records, and grading contracts. Grading needs Claude.
Everything else works without AI.

- **Ollama:** free, and the text stays on your computer, unless you pick one of
  Ollama's cloud models or run Ollama on another computer. The app says where the
  text goes. Start Ollama and any chat model you have appears in the app.
- **Claude:** install the
  [ant command](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)
  and run `ant auth login`, or set `ANTHROPIC_API_KEY`. Then restart Recompete.
  The app shows an estimated cost first. Anthropic normally
  keeps the text for 30 days.

Recompete never stores your key, and the model gets no tools. Words it picks are
dropped unless they were on the list. A draft is checked against your text:

- **Services:** dropped unless a sentence backs them up.
- **Certifications:** ticked only if a sentence backs them up. Sentences about
  partners, customers or the past don't count.
- **States:** chosen only if the text says the company works there. An office
  address isn't enough, because choosing a state hides work elsewhere.

These are simple word checks and can be fooled. AI makes mistakes too, small local
models most of all, so check the draft before you save it.

## Privacy

Recompete runs on your computer and has no accounts, tracking or server of its
own. Only this computer can open it. It connects to other computers when you:

- **Update the data:** it downloads from SAM.gov and USAspending.gov. Nothing
  about your company is sent.
- **Have a website read:** it opens up to 6 pages of the site you give it.
- **Have a draft written:** the text goes to the model you picked, as described
  above.
- **Look for words:** your company's description and phrases, and a list of words
  from contract records, go to the model you picked.
- **Grade with AI:** your company's description, phrases and examples, and the
  public descriptions of contracts that fit, go to Anthropic.

Your company and the data are in `recompete.db`, which isn't encrypted. The
notices include the names, email addresses and phone numbers that agencies
publish for each one. Recompete keeps every notice it has downloaded, also after
SAM.gov removes it, until you delete the file.

## How it works

| Folder | What it does |
|---|---|
| `src/recompete/sources` | Downloads notices and contracts |
| `src/recompete/store` | Keeps them in one SQLite file, and searches it |
| `src/recompete/matching` | The rules for fit and for links |
| `src/recompete/ai` | Reads a website or file, and drafts a company from it |
| `src/recompete/api` | The local web server |
| `web` | The screens, in React. [Design notes](web/DESIGN.md) |

## How it was built

Recompete is a rebuild of Bid Scanner, a proof of concept I made in 2026 for my
internship capstone. It searched federal and state sites for open bids and
expiring contracts, scored them with keyword rules for one kind of company, and
wrote the results to an Excel file.

Recompete keeps the idea and the simple rules, and changes the rest. It works
for any company, keeps the data in a searchable app on your own computer, and
links expiring contracts to the notices that may replace them.

I decided what it should do, tested it, and chose what to fix after two rounds
of AI review. Claude, Anthropic's AI model, wrote the code from scratch in one
day in December 2026.

## Work on it

Problems and pull requests are welcome. To run what GitHub checks on every push:

    uv run ruff check
    uv run ruff format --check
    uv run mypy
    uv run pytest
    cd web
    npm test
    npm run build

The tests use made-up records and need no download, key or model.

To see changes to the screens as you make them, leave the app running on port
8484, run `npm run dev` in `web`, and open http://localhost:5173. To try things
without touching your own data, start the app with `--db test.db`.

To add a data source, start with
[sources/base.py](src/recompete/sources/base.py).

## License

MIT
