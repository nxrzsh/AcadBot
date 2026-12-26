import test from "node:test";
import assert from "node:assert/strict";

import { attendanceStatus, barBlocks, dateTime, fileSize, percent, plural, roleLabel, shortDate } from "../../frontend/js/format.js";

test("percent shows one decimal and a dash when unknown", () => {
  assert.equal(percent(80), "80.0%");
  assert.equal(percent(66.6667), "66.7%");
  assert.equal(percent(null), "–");
  assert.equal(percent(undefined), "–");
});

test("plural", () => {
  assert.equal(plural(1, "class", "classes"), "1 class");
  assert.equal(plural(0, "class", "classes"), "0 classes");
  assert.equal(plural(8, "class", "classes"), "8 classes");
});

test("file sizes", () => {
  assert.equal(fileSize(0), "0 B");
  assert.equal(fileSize(512), "512 B");
  assert.equal(fileSize(1536), "1.5 KB");
  assert.equal(fileSize(5 * 1024 * 1024), "5.0 MB");
});

test("dates are written out so nobody has to guess day and month order", () => {
  assert.equal(shortDate("2026-12-01"), "1 Dec 2026");
  assert.equal(shortDate("2026-01-31"), "31 Jan 2026");
  assert.equal(shortDate(null), "–");
  assert.equal(shortDate("garbage"), "garbage");
});

test("date and time can be pinned to a time zone", () => {
  assert.equal(dateTime("2026-12-22T10:05:00Z", "UTC"), "22 Dec 2026, 10:05");
  assert.equal(dateTime(null), "–");
});

test("role labels", () => {
  assert.equal(roleLabel("admin"), "Administrator");
  assert.equal(roleLabel("staff"), "Teaching staff");
  assert.equal(roleLabel("student"), "Student");
  assert.equal(roleLabel("other"), "other");
});

test("bar blocks are rounded, clamped and empty without data", () => {
  assert.equal(barBlocks(80, 20), 16);
  assert.equal(barBlocks(0, 20), 0);
  assert.equal(barBlocks(100, 20), 20);
  assert.equal(barBlocks(140, 20), 20);
  assert.equal(barBlocks(-5, 20), 0);
  assert.equal(barBlocks(null, 20), 0);
});

const standing = (over) => ({ has_data: true, classes_held: 40, classes_attended: 32, percentage: 80, meets_threshold: true, classes_can_miss: 2, classes_needed: null, ...over });

test("above the minimum, with classes to spare", () => {
  const s = attendanceStatus(standing({}), 75);
  assert.equal(s.tone, "good");
  assert.equal(s.text, "At or above 75%. You can still miss 2 more classes.");
});

test("above the minimum with nothing to spare", () => {
  const s = attendanceStatus(standing({ classes_can_miss: 0 }), 75);
  assert.equal(s.text, "At or above 75%. You cannot miss any more classes.");
  assert.equal(attendanceStatus(standing({ classes_can_miss: 1 }), 75).text, "At or above 75%. You can still miss 1 more class.");
});

test("below the minimum", () => {
  const low = standing({ meets_threshold: false, percentage: 70, classes_can_miss: null, classes_needed: 8 });
  assert.deepEqual(attendanceStatus(low, 75), { tone: "bad", text: "Below 75%. Attend the next 8 classes in a row to reach it." });
  assert.equal(attendanceStatus({ ...low, classes_needed: 1 }, 75).text, "Below 75%. Attend the next class to reach it.");
});

test("below the minimum and out of reach", () => {
  const gone = standing({ meets_threshold: false, classes_can_miss: null, classes_needed: null });
  assert.equal(attendanceStatus(gone, 100).text, "Below 100%, and it can no longer be reached this term.");
});

test("no data or no classes yet", () => {
  assert.deepEqual(attendanceStatus({ has_data: false }, 75), { tone: "none", text: "No attendance has been uploaded yet." });
  assert.deepEqual(attendanceStatus(standing({ classes_held: 0, percentage: null, meets_threshold: null }), 75), { tone: "none", text: "No classes have been held yet." });
});

import { describeRows } from "../../frontend/js/format.js";

test("an upload's rows are described with skipped rows only when there are some", () => {
  assert.equal(describeRows({ rows_accepted: 40, rows_skipped: 0 }), "40 rows");
  assert.equal(describeRows({ rows_accepted: 1, rows_skipped: 0 }), "1 row");
  assert.equal(describeRows({ rows_accepted: 38, rows_skipped: 2 }), "38 rows, 2 skipped");
  assert.equal(describeRows({ rows_accepted: 0, rows_skipped: 1 }), "0 rows, 1 skipped");
});

import { attendancePreviewText } from "../../frontend/js/format.js";

test("the attendance preview says what will be saved, skipped and replaced", () => {
  assert.equal(attendancePreviewText({ accepted: 30, skipped: 0, replacing: 0 }), "30 students will be saved.");
  assert.equal(attendancePreviewText({ accepted: 1, skipped: 0, replacing: 0 }), "1 student will be saved.");
  assert.equal(attendancePreviewText({ accepted: 28, skipped: 2, replacing: 0 }), "28 students will be saved. 2 rows will be skipped.");
  assert.equal(attendancePreviewText({ accepted: 30, skipped: 1, replacing: 12 }), "30 students will be saved. 1 row will be skipped. 12 will replace numbers uploaded earlier.");
  assert.equal(attendancePreviewText({ accepted: 5, skipped: 0, replacing: 1 }), "5 students will be saved. 1 will replace numbers uploaded earlier.");
  assert.equal(attendancePreviewText({ accepted: 0, skipped: 4, replacing: 0 }), "Nothing can be saved. 4 rows will be skipped.");
});

test("handoverText is a ready-to-send message with the address, login ID and temporary password", async () => {
  const { handoverText } = await import("../../frontend/js/format.js");
  const text = handoverText({ instituteName: "Greenfield University", siteUrl: "https://chat.greenfield.example/", loginId: "miyer", password: "Kq7mXw3RtB2n" });
  assert.equal(
    text,
    [
      "Greenfield University: your AcadBot account",
      "Sign in at: https://chat.greenfield.example/",
      "Login ID: miyer",
      "Temporary password: Kq7mXw3RtB2n",
      "You will be asked to choose your own password the first time you sign in.",
    ].join("\n"),
  );
});

test("handoverText keeps the password exactly as given, spaces and symbols included", async () => {
  const { handoverText } = await import("../../frontend/js/format.js");
  const text = handoverText({ instituteName: "X", siteUrl: "http://a/", loginId: "a b", password: " p&w<1> " });
  assert.ok(text.includes("Temporary password:  p&w<1> \n"), text);
  assert.ok(text.includes("Login ID: a b\n"));
});

test("assignmentSummary says how many assignments the ticked boxes will make", async () => {
  const { assignmentSummary } = await import("../../frontend/js/format.js");
  assert.equal(assignmentSummary(2, 3), "2 sections × 3 subjects = 6 assignments.");
  assert.equal(assignmentSummary(1, 1), "1 section × 1 subject = 1 assignment.");
  assert.equal(assignmentSummary(0, 3), "Tick at least one section and one subject.");
  assert.equal(assignmentSummary(2, 0), "Tick at least one section and one subject.");
});
