# Guide

Who does what, in the order you will do it. Everything here is done in the web frontend.

## The three kinds of people

1. **Administrator.** Sets up the institute, the AI provider, classes and sections, subjects, staff and students. Can also upload attendance for any section. The administrator picks their own title (Principal, HOD, Registrar and so on).
2. **Staff.** Any academic title. Uploads attendance for the sections and subjects the administrator assigned to them, and sees their own uploads.
3. **Student.** Chats with the bot and sees their own class, teachers and attendance. Nothing else.

## Administrator: first set-up

1. **Setup wizard.** The first time you open the site you are asked for the `SETUP_TOKEN` from your `.env` file, your institute's name, its type, and the first administrator. This screen disappears once an institute exists.
2. **Institute.** Add a logo (PNG, JPEG or WebP, up to 1 MB), set the minimum attendance percentage students are measured against, and choose the look of the site for each side, and write the note the bot can share (timings, fees, rules, contacts). Students can read anything the bot says, so keep private details out of it.
   The look has two settings, one for teachers and administrators and one for students. **Plain** is an easy-to-read typeface with larger text and is the default for teachers and administrators, who spend longer on the site and are often older. **Pixel** is the retro game style and is the default for students. Change either at any time; it applies the next time the page loads. The sign-in and set-up screens always use Plain.
3. **AI assistant.** Choose a provider, a model and paste the API key. The key is stored encrypted and is never shown again, only its last four characters. Press **Test the connection** to check it. Without a working provider, students are told chat is not available yet. Read [the privacy notes](limitations.md#privacy-and-the-ai-provider) first.
4. **Classes and subjects.** Add your classes (or semesters, or batches, whichever word you chose), the sections inside them, and the subjects. You can skip adding classes and sections by hand: the student import creates any that are missing.
5. **Staff.** Add each staff member with a login ID, a title and a temporary password (a readable one is suggested for you). They must choose their own password the first time they sign in. Then, under **Teaching assignments**, assign each teacher to a section and subject. A teacher can only upload attendance for what they are assigned, and students see them as that subject's teacher.
6. **Students.** Import the student list (format below). Checking a file changes nothing: you see how many students would be created or updated and every row with a problem. Only a file with no problems can be confirmed, and it must be the very file you checked.

## Student list format (CSV)

The first row names the columns:

```
student_id,name,level,section,password
S100,Asha Verma,Semester 1,A,Welcome-2026
S101,Ravi Kumar,Semester 1,B,Welcome-2026
```

1. `level` is the class, semester or batch. `section` is the section inside it. Missing ones are created.
2. `password` is the temporary password you hand to the student: at least 8 characters, and they must change it at first sign-in. It is required for a new student. For a student who already exists it is ignored.
3. A `student_id` that already exists is updated (name and section). You can re-import a corrected list. Their password is never changed by an import; use **Reset password** on the Students page for that.
4. Up to 5000 rows and 2 MB. Commas, semicolons and tabs are all accepted as separators.

Deleting a student removes their account, their attendance and their chat history for good. You must type their student ID to confirm.

## Staff: uploading attendance

Open **Attendance**, pick the section and subject, choose the file, and press **Check the file**. You see how many students will be saved, which rows will be skipped and why, and how many students already have numbers that this file will replace. Press **Save** only when it looks right.

The file needs one row per student with three things: the student ID, the classes held and the classes attended. Column names are matched loosely, so headings such as "Roll No", "USN", "Reg No", "Total Classes", "Conducted" and "Present" work. Title rows above the header are fine.

1. **CSV and Excel (.xlsx)** are read reliably. Old `.xls` files must be saved as `.xlsx` first.
2. **PDF** is read on a best-effort basis. It works for PDFs exported from a spreadsheet, where the attendance is a real table. It cannot read scanned pages or photographs. Always read the check screen before saving.
3. Rows are skipped, never guessed. A student who is not in the section you chose, an attended count larger than the held count, or a missing number each give a skipped row with the reason.
4. The date you enter is the day the counts are "up to". Leave it empty for today.

Uploading again for the same section and subject replaces those students' numbers. It is a replacement, not an addition, so upload the running totals, not just the latest week.

## Student: the chat

A student signs in, changes the temporary password, and lands on the chat. Beside it they see their class, their subjects with teachers, and their attendance per subject and overall: classes attended, the percentage, and either how many more classes they can miss or how many in a row they must attend to get back to the minimum. Those numbers come from the server, not from the AI.

1. Press Enter to send, Shift+Enter for a new line. A question can be up to 2000 characters.
2. A student can have one question in flight at a time and ask up to 10 a minute (the administrator can change this, see [deployment](deployment.md)).
3. **Clear chat** deletes their conversation permanently.
4. Long conversations are summarised automatically so the bot keeps the thread without sending the whole history every time.

## Administrator: everyday jobs

1. **Reset a password.** On the Staff page for staff, on the Students page for students. The person is signed out everywhere and must choose a new password at their next sign-in.
2. **Turn a staff account off.** They can no longer sign in; their past uploads stay. You can turn the account back on. The last active administrator cannot be turned off or demoted.
3. **See what was uploaded.** **Uploads** lists every attendance upload with who, when, which section and subject, and how many rows. Filter by person, section, subject and date.
