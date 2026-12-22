# Limitations

What AcadBot does not do yet, what it can get wrong, and what to decide before you switch it on.

## Privacy and the AI provider

AcadBot has no AI of its own. Every question a student asks is sent over the internet to the provider the administrator chose, and the answer comes back. That is how it works with any provider, so decide with your eyes open.

1. **What is sent.** The student's question and the recent conversation, their class and section, their subjects and teachers' names and titles, their own attendance numbers, the note the administrator wrote under Institute, and the institute's name. **Never sent:** the student's name, login ID or password, and anything about any other student.
2. **What the provider does with it** is governed by the provider's own terms and your agreement with them, not by AcadBot. Check how long they keep requests and whether they train on them, and use a plan or setting that suits student data in your country.
3. **Students can type anything.** If a student writes their own name, phone number or a personal problem into the chat, that text goes to the provider too. Tell students not to.
4. **Stored here.** Chat history is stored in your own database, per student, and is visible to nobody but that student through the app. The administrator can delete a student's account, which deletes their chat. Anyone with direct access to your database server can read it, so protect the server and its backups.
5. **The provider key** is stored encrypted with `SECRETS_KEY`. Anyone who holds both your database and your `.env` can recover it.

## What the bot can get wrong

1. The numbers (percentages, classes you can miss) are calculated by the server and shown in the side panel, so they are dependable if the uploaded files were. The bot's wording around them comes from an AI model and can occasionally be wrong or vague. The side panel is the source of truth.
2. The bot only knows what the administrator and teachers have put in: structure, teachers, attendance and the institute note. It does not know your syllabus, timetable, fees or rules unless they are in that note. Answering from uploaded documents is the next big feature.
3. Model names change over time. The suggestions in the AI settings are only suggestions; you can type any model name your provider accepts, and **Test the connection** tells you if it works.

## Not built yet

1. **Answering from documents.** Teachers and the administrator uploading syllabi, circulars and rules, with the bot answering from them and citing where. The Uploads page already has room for documents; the switch that lets staff upload institute-wide documents is stored but has no effect yet.
2. **Unanswered questions for teachers.** A list of what the bot could not answer, with students' identities hidden.
3. **Grades and fees.** Only attendance is tracked per student today.
4. **Password recovery by the student.** There is no "forgot password" email, because the app sends no email. The administrator resets passwords on the Staff and Students pages.
5. **Recovering a lost administrator.** If the only administrator forgets their password and no other administrator exists, there is no screen to fix it. Keep at least two administrators. As a last resort the password hash can be replaced directly in the database.
6. **Single sign-on** with an institute's existing accounts, and **languages other than English** in the frontend.
7. **Streaming answers.** Replies appear whole when the provider has finished.

## Known limits

1. **PDF attendance** is best-effort. It reads real tables, such as a spreadsheet exported to PDF. It cannot read scans or photos, and a table whose header text wraps over several lines may not be recognised. The check screen shows what was understood before anything is saved, and CSV or Excel is always more reliable.
2. **One server.** The chat limits (one question at a time per student, questions per minute) and the sign-in throttle are held in the app's memory. That is correct for the single container this ships as; if you run several copies behind a load balancer, each enforces its own limits and the limits become looser.
3. **Attendance is replaced, not merged.** An upload overwrites the numbers it contains for that section and subject. Uploading an older file over newer numbers is allowed, and nothing warns you; read the "will replace numbers uploaded earlier" line on the check screen.
4. **Sizes.** Student lists: 5000 rows and 2 MB. Attendance files: 2 MB. Logos: 1 MB. Questions: 2000 characters.
5. **Changing the key.** Replacing `SECRETS_KEY` or `JWT_SECRET` has the effects described in [deployment](deployment.md).
6. **Phones.** The frontend works on a phone, but wide tables scroll sideways inside their box.
7. **Sessions.** When a sign-in expires you are returned to the sign-in page without an explanation.
8. **Not independently tested.** The automated tests cover the server and the frontend's logic, and each screen was checked by hand in Chrome. It has not been tested against every AI provider, in Safari or Firefox, or under heavy real-world load, and it has not had an external security review. Review it before trusting it with real student records.
