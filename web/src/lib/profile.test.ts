import { expect, test } from "vitest";
import { EMPTY, sameProfile, withSettings } from "./profile";

const drafted = { ...EMPTY, name: "New", keywords: ["mowing"], naics: ["561730"], statuses: ["wosb"], states: ["CO"] };

test("a new draft keeps the settings it can't know", () => {
  const before = { ...EMPTY, keywords: ["old"], exclude: ["snow"], statuses: ["small"], states: ["OH"], max_value: 250_000 };
  const { profile, kept } = withSettings(drafted, before);
  expect(profile).toEqual({ ...drafted, exclude: ["snow"], statuses: ["small", "wosb"], states: ["OH"], max_value: 250_000 });
  expect(kept).toHaveLength(4);
});

test("a draft stands alone when there is nothing to keep", () => {
  expect(withSettings(drafted, null)).toEqual({ profile: drafted, kept: [] });
  expect(withSettings(drafted, EMPTY)).toEqual({ profile: drafted, kept: [] });
});

test("a large business never becomes a small one", () => {
  expect(withSettings(drafted, { ...EMPTY, statuses: ["large"] }).profile.statuses).toEqual(["large"]);
});

test("the save date doesn't count as a change", () => {
  expect(sameProfile(EMPTY, { ...EMPTY, updated: "2026-12-24" } as typeof EMPTY)).toBe(true);
  expect(sameProfile(EMPTY, drafted)).toBe(false);
});
