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
5. **Staff.** Add each staff member with a login ID, a title and a temporary password (a readable one is suggested for you). After you create the account (or use **Reset password** later), a box shows a ready-to-send message with the address, login ID and temporary password, and a **Copy** button. **That is the only time the password is shown**: the app keeps just a scrambled copy and cannot show it again, so copy it before choosing **Done**. If it is lost, reset the password. They must choose their own password the first time they sign in. Then, under **Teaching assignments**, pick a teacher and tick every section and every subject they teach (**Select all or none** helps); each tick pairs with each other tick, and a line under the lists tells you how many assignments that makes. Pairs that already exist are skipped. A teacher can only upload attendance for what they are assigned, and students see them as that subject's teacher.
   - **Letting staff ask for an account (optional).** Tick **Teaching staff may ask for an account from the sign-in page** under **Institute**. The sign-in page then shows **Request one**; the teacher gives their name, title, a login ID and a password. Nothing works until you open **Staff**, look under **Requests waiting** and choose **Approve** (or **Decline**). Approve only people you recognise: the app sends no email, so your own judgement is the check. An approved person is teaching staff with the password they chose and no sections, so assign them as above. Switch the tick off again when your staff have signed up.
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

## Staff: uploading documents

Open **Teaching**, find **Upload a document**, choose who it is for, pick the file and press **Upload the document**. The file is read in the background; under **Your uploads** its line says "Being read", then "Ready" (or why it could not be read). Only a ready document is used to answer students.

1. **Who it is for.** Your own sections (optionally one subject, which is only a label) or, if the administrator allows it, the whole institute. A section document is seen only by students of that section.
2. **What can be read.** PDF, Word (.docx), Markdown and text, up to the size shown on the form (4 MB unless the administrator raised the request limit). Scanned pages and photos have no text and are refused with a message. Old .doc files must be saved as .docx.
3. **Replacing.** Uploading a file with the same name for the same place replaces the old one.
4. **Removing.** **Remove** on a line stops the bot using it at once. The line stays in the list so there is a record.
5. **Write for a reader.** The bot answers from short passages, so clear headings and complete sentences work better than tables of numbers or scanned forms.

## Staff: unanswered questions

On **Teaching**, **Unanswered questions** lists what students asked that the bot could not answer from your documents, for the sections you teach, with how many times it was asked. Nobody's name is recorded. Questions from a section with fewer than 5 students are not shown to teachers at all (only to the administrator), so nobody can tell who asked. The words of a question can still point to a person, so keep the list to staff. Add the missing document, or tell students the answer, then press **Dismiss**.

## Student: the chat

A student signs in, changes the temporary password, and lands on the chat. Beside it they see their class, their subjects with teachers, and their attendance per subject and overall: classes attended, the percentage, and either how many more classes they can miss or how many in a row they must attend to get back to the minimum. Those numbers come from the server, not from the AI.

1. Press Enter to send, Shift+Enter for a new line. A question can be up to 2000 characters.
2. A student can have one question in flight at a time and ask up to 10 a minute (the administrator can change this, see [deployment](deployment.md)).
3. **Clear chat** deletes their conversation permanently.
4. Long conversations are summarised automatically so the bot keeps the thread without sending the whole history every time.
5. When an answer comes from the institute's documents, **Sources** under it names the documents, with the page for PDFs. If the bot cannot answer, it says so and suggests asking the teacher or the office.

## Administrator: everyday jobs

1. **Reset a password.** On the Staff page for staff, on the Students page for students. The person is signed out everywhere and must choose a new password at their next sign-in.
2. **Turn a staff account off.** They can no longer sign in; their past uploads stay. You can turn the account back on. The last active administrator cannot be turned off or demoted.
3. **See what was uploaded.** **Uploads** lists every attendance upload and document with who, when, which section and subject, and (for documents) whether it is ready. Filter by person, section, subject, type and date. You can **Remove** any document there.
4. **Upload a document yourself.** **Documents** uploads for the whole institute or any section.
5. **Allow or stop institute-wide uploads by staff.** The checkbox under **Institute**. Switching it off stops new uploads; documents already uploaded stay until removed.
6. **Read the unanswered questions.** **Unanswered** shows everything, including questions from small sections, without a section.
