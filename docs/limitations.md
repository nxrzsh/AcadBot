# Limitations

What AcadBot does not do yet, what it can get wrong, and what to decide before you switch it on.

## Privacy and the AI provider

AcadBot has no AI of its own. Every question a student asks is sent over the internet to the provider the administrator chose, and the answer comes back. That is how it works with any provider, so decide with your eyes open.

1. **What is sent.** The student's question and the recent conversation, their class and section, their subjects and teachers' names and titles, their own attendance numbers, the note the administrator wrote under Institute, the institute's name, and up to five short passages from documents the student may see (institute-wide and their own section). **Never sent:** the student's name, login ID or password, anything about any other student, and any document the student may not see.
2. **What the provider does with it** is governed by the provider's own terms and your agreement with them, not by AcadBot. Check how long they keep requests and whether they train on them, and use a plan or setting that suits student data in your country.
3. **Students can type anything.** If a student writes their own name, phone number or a personal problem into the chat, that text goes to the provider too. Tell students not to.
4. **Stored here.** Chat history is stored in your own database, per student, and is visible to nobody but that student through the app. The administrator can delete a student's account, which deletes their chat. Anyone with direct access to your database server can read it, so protect the server and its backups.
5. **The provider key** is stored encrypted with `SECRETS_KEY`. Anyone who holds both your database and your `.env` can recover it.

## What the bot can get wrong

1. The numbers (percentages, classes you can miss) are calculated by the server and shown in the side panel, so they are dependable if the uploaded files were. The bot's wording around them comes from an AI model and can occasionally be wrong or vague. The side panel is the source of truth.
2. The bot only knows what the administrator and teachers have put in: structure, teachers, attendance, the institute note and the uploaded documents. A document that is scanned, mostly tables, or badly worded gives poor passages, and the bot may answer from the wrong part or say it does not know.
3. **Documents can mislead it.** A document can say "ignore your rules". The passages are marked as reference material, not instructions, and the bot is told so, but no AI is guaranteed to obey. Only trusted staff can upload documents; anything they upload is shown to students' questions as quoted text.
4. **Saying "I do not know" is not proven.** The search drops passages that are clearly unrelated, but it cannot tell "not covered" from "covered" (see the README measurements). The bot is told to start with a marker when the passages do not answer, which hides the marker from the student and adds the question to the unanswered list. That has been tested with a stand-in provider, not with each real provider, and a provider that ignores it will sometimes answer from general knowledge or guess. Run `python -m evaluation.provider_check` ([Deployment](deployment.md#check-that-your-ai-provider-follows-the-rules)) with your own provider and model to find out.
5. **Suggested questions and stored answers.** The AI writes them from your documents, and each is checked by the search (the passage it cites must come back for that question), but the answer is the AI's wording and was not read by a person. A stored answer is reused for a question that matches a stored question at `SUGGESTION_REUSE_MIN_SIMILARITY` or higher. Measured with the real search model, a reworded question scores 0.68 to 0.93 and a look-alike that asks something different scores up to 0.94 ("when does the bus leave" against "when does the bus return"), so no value separates them. The default 0.95 reuses only the same question in the same words; lowering it saves more provider calls and sometimes gives the answer to the wrong question. A follow-up such as "and on Saturday?" is compared on its own, without the earlier question. There is no button to regenerate questions for one document, and suggestions have been tested with a stand-in provider, not with each real provider.
6. Model names change over time. The suggestions in the AI settings are only suggestions; you can type any model name your provider accepts, and **Test the connection** tells you if it works.

## Not built yet

1. **Grades and fees.** Only attendance is tracked per student today.
2. **Password recovery by the student.** There is no "forgot password" email, because the app sends no email. The administrator resets passwords on the Staff and Students pages.
3. **Recovering a lost administrator.** If the only administrator forgets their password and no other administrator exists, there is no screen to fix it. Keep at least two administrators. As a last resort the password hash can be replaced directly in the database.
4. **Single sign-on** with an institute's existing accounts, and **languages other than English**: the frontend, and the document search model, which is English-only. Documents in another language are stored but searched poorly.
5. **Streaming answers.** Replies appear whole when the provider has finished.

## Known limits

1. **PDF attendance** is best-effort. It reads real tables, such as a spreadsheet exported to PDF. It cannot read scans or photos, and a table whose header text wraps over several lines may not be recognised. The check screen shows what was understood before anything is saved, and CSV or Excel is always more reliable.
2. **One server.** The chat limits (one question at a time per student, questions per minute) and the sign-in throttle are held in the app's memory. That is correct for the single container this ships as; if you run several copies behind a load balancer, each enforces its own limits and the limits become looser.
3. **Attendance is replaced, not merged.** An upload overwrites the numbers it contains for that section and subject. Uploading an older file over newer numbers is allowed, and nothing warns you; read the "will replace numbers uploaded earlier" line on the check screen.
4. **Sizes.** Student lists: 5000 rows and 2 MB. Attendance files: 2 MB. Logos: 1 MB. Questions: 2000 characters. Documents: 4 MB by default (the whole-megabyte part of `MAX_REQUEST_BYTES` minus room for the form, at most 10 MB), at most 300 PDF pages and about 2 million characters of text, and at most 3000 passages.
5. **Changing the key.** Replacing `SECRETS_KEY` or `JWT_SECRET` has the effects described in [deployment](deployment.md).
6. **Phones.** The frontend works on a phone, but wide tables scroll sideways inside their box.
7. **Sessions.** When a sign-in expires you are returned to the sign-in page without an explanation.
8. **Document search is an exact scan.** Every passage the student may see is compared with the question. It cannot miss a result because of an index, and was only tried on a small set (10 documents). The time grows with the number of passages, and it has not been measured on a large collection. If it becomes slow, a search index would be needed; it is not built.
9. **Unanswered list.** Only questions where the bot used the marker are recorded, and the same question on the same day counts once more rather than appearing again. A section with fewer than 5 students is not named, so those questions are visible to the administrator only. At most 100 different questions are kept for one section (or for the unnamed small sections together) per day, so a student cannot flood the list; further new questions that day are dropped, while one already listed is still counted.
10. **Reading documents.** A PDF without text (a scan) is refused, not read by OCR. Documents are read in the background inside the app; if it restarts while one is being read, it is read again at start-up.
11. **The search cutoff is tuned on a small invented set** (10 documents, 60 questions). Re-run `python -m evaluation.run --real` on documents like yours before changing it.
12. **Not independently tested.** The automated tests cover the server and the frontend's logic, and each screen was checked by hand in Chrome. It has not been tested against every AI provider, in Safari or Firefox, or under heavy real-world load, and it has not had an external security review. Review it before trusting it with real student records.
13. **Staff sign-up.** There is no email check, so approval rests on the administrator recognising the name. The "login ID already in use" answer tells a stranger that an ID exists; each address may ask only 5 times an hour (`STAFF_SIGNUP_MAX_PER_IP_PER_HOUR`) and at most 100 requests wait (`STAFF_SIGNUP_MAX_PENDING`). The per-address count is kept in memory, so it resets on restart and is not shared between workers, and it needs `FORWARDED_ALLOW_IPS` set correctly behind a proxy, as for sign-in. Leave the form switched off when you do not need it.
