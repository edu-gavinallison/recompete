# Recompete

Find government contracts before they come up for bid again.

Recompete puts two public datasets side by side on your own computer: every
active notice on SAM.gov, and the federal contracts on USAspending.gov that are
about to expire. No account or API key is needed.

**Status:** early development.

## Run from source

You need [uv](https://docs.astral.sh/uv/) and Node 22 or newer.

    cd web && npm ci && npm run build && cd ..
    uv run recompete

## What it covers

- **SAM.gov notices:** everything in the daily public file.
- **USAspending contracts:** service contracts worth $25,000 or more that
  ended in the last 90 days or end in the next year, for every federal agency.
  That's about 170,000 contracts. The first download takes around 30 minutes,
  and you can use the app meanwhile. Later updates fetch only what changed, with
  a full download every 30 days. `uv run recompete sync --full` forces one.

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

When you choose states, notices that don't say where the work is still show,
because most leave it out.

## Finding the replacement notice

Recompete links an expiring contract to the live notice that may replace it.
No public record says which notice replaces which contract, so there are two
kinds of link, and each shows its reasons:

- **Named:** the notice gives the contract's number.
- **Likely:** the notice and contract share a type of work, telling words, and
  dates and places that don't conflict. They come from the same buying office,
  or from the same department when nearly all the words match.

On the data of 24 December 2026 there were 363 links, 306 of them likely. Two
checks of the likely ones:

- **How often they're right:** of 45 picked at random, 28 looked right from the
  published text, 4 looked wrong, and 13 couldn't be settled. A later rule
  removed 2 of the 4.
- **How many they miss:** open and early notices named a contract 33 times. With
  the number hidden, the rules found the right contract 8 times, never picked a
  wrong one, and proposed nothing the other 25 times.

So no link doesn't mean no replacement is out, and a likely link is a lead to
check. Construction, one-off ship repairs and goods are never linked.

## AI, if you want it

Only writing the draft from a website, file or description uses AI. Everything
else works without it.

- **Ollama:** free, and the text stays on your computer. Start Ollama and any
  chat model you have appears in the app.
- **Claude:** `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
  The app shows an estimated cost first. Anthropic keeps the text for 30 days.

Recompete never stores your key. The model gets no tools, and services it can't
back up with a sentence from your text are dropped.

## License

MIT
