# Recompete

Find government contracts before they come up for bid again.

Recompete puts two public datasets side by side on your own computer: every
active notice on SAM.gov, and the federal contracts on USAspending.gov that are
about to expire. No account or API key is needed.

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

End dates are current ones. Option years that haven't been used yet can push
them back, so check a contract's record before planning around its date.

## Your company

Tell Recompete what you do and it finds the notices and contracts that fit. Give
it your website, a PDF or Word file, or a few sentences, or fill in the form
yourself. You review the draft before it's used and can change it at any time.

Matching uses plain rules, not AI, and every record says why it fits:

- **Strong:** your words in the title, and your industry.
- **Good:** your words in the title, or your industry plus your words in the text.
- **Possible:** your industry only, or several of your words in the text of a
  record with no industry.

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

Recompete links an expiring contract to the live notice that may replace it.
No public record says which notice replaces which contract, so there are two
kinds of link, and each shows its reasons:

- **Named:** the notice gives the contract's number.
- **Likely:** the notice and contract share a type of work, telling words, and
  dates and places that don't conflict. They come from the same buying office,
  or from the same department when nearly all the words match. An office and its
  site can be in different states, so when the wording is nearly the same, a
  different state is shown and not treated as a conflict.

On the data of 24 December 2026 there were 363 links, 306 of them likely. Two
checks of the likely ones:

- **How often they're right:** of 45 picked at random, 28 looked right from the
  published text, 4 looked wrong, and 13 couldn't be settled. A later rule
  removed 2 of the 4.
- **How many they miss:** open and early notices named a contract 33 times. With
  the number hidden, the rules found the right contract 8 times, never picked a
  wrong one, and proposed nothing the other 25 times.

So no link doesn't mean no replacement is out, and a likely link is a lead to
check. Construction,
building maintenance and repair (service codes Y and Z), one-off ship repairs
and goods are never linked as likely.

## AI, if you want it

Only writing the draft from a website, file or description uses AI. Everything
else works without it.

- **Ollama:** free, and the text stays on your computer. Start Ollama and any
  chat model you have appears in the app.
- **Claude:** install the
  [ant command](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)
  and run `ant auth login`, or set `ANTHROPIC_API_KEY`. Then restart Recompete.
  The app shows an estimated cost first. Anthropic keeps the text for 30 days.

Recompete never stores your key, and the model gets no tools. A service is
dropped unless a sentence from your text backs it up, and a certification is
ticked only if the text names it. AI still makes mistakes, small local models
most of all, so check the draft before you save it.

## License

MIT
