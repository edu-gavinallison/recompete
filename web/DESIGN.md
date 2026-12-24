# Interface notes

The app is a work tool for scanning short and very long lists. It should look plain and read fast.

## Rules

- **Color has one job each.** Blue marks what you can act on or have selected. Amber and red appear only on dates that are close. Everything else is neutral.
- **Fit is shown twice:** three steps and a word, never color alone. The record itself says why it fits.
- **A link between records is a claim, so it shows its evidence.** Say "possible" unless one record names the other.
- **One typeface,** IBM Plex Sans, in weights 400, 500 and 600. Nothing under 12px on a desktop.
- **Sentence case.** Agencies publish names in capitals; `lib/format.ts` makes them readable.
- **Numbers and dates line up on the right.** Titles get the widest column and up to two lines.

## Screens

| Screen | Question it answers | Form |
|---|---|---|
| Overview | What needs me now, and what is coming? | Closing dates first, then a year of expiring contracts |
| Opportunities | Which of these do I bid on? | A full-width table that narrows to a list when a record opens |
| Recompetes | Whose contract ends when? | Month chart that filters the table below it |
| Company | What am I looking for? | A form, with the number of matches always beside it |

Check every screen with 0, 10 and 38,000 records, in light and dark, at 1440px, 1024px and phone width.
