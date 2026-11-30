import { describe, expect, it } from "vitest";
import { dollars, duration, initials, label, statusTone } from "../lib/format";

describe("dashboard formatting", () => {
  it("preserves unknown durations and settled zero balances", () => {
    expect(duration(undefined)).toBe("—");
    expect(duration(0)).toBe("0m 0s");
    expect(duration(125)).toBe("2m 5s");
    expect(dollars(0)).toBe("$0.00");
    expect(dollars(null)).toBe("—");
  });

  it("formats known and missing call states", () => {
    expect(label(null)).toBe("Not started");
    expect(label("SUBMISSION_UNKNOWN")).toBe("Submission unknown");
    expect(statusTone("SUBMISSION_UNKNOWN")).toBe("red");
    expect(statusTone("REPORT_READY")).toBe("green");
    expect(initials("  Neha  Patel ")).toBe("NP");
  });
});
