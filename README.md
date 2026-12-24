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
- **USAspending contracts:** service contracts worth $1 million or more that
  ended in the last 90 days or end in the next year, for every federal agency.

End dates are current ones. Option years that haven't been used yet can push
them back, so check a contract's record before planning around its date.

## License

MIT
