import { describe, expect, it } from "vitest";
import { formatBytes, formatDuration, parseTags, platformLabel } from "./utils";

describe("frontend utilities", () => {
  it("normalizes and deduplicates hashtags", () => {
    expect(parseTags("#One, two\none, ,Three")).toEqual(["One", "two", "Three"]);
  });
  it("formats media metadata", () => {
    expect(formatBytes(1024)).toBe("1.0 Ko");
    expect(formatDuration(65_000)).toBe("1:05");
  });
  it("labels official platforms", () => {
    expect(platformLabel("youtube")).toBe("YouTube");
  });
});
