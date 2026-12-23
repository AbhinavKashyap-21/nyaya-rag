# Search accuracy

A question passes when every authority it needs is among the first five sections found, or when a question the library can't answer is refused. This measures the search only, not whether the written answer is right.

| Questions | Passed | What it shows |
| :--- | :--- | :--- |
| Final check, never used before | 73/100 | Best estimate for new questions |
| Earlier check, since used for tuning | 91/106 (85.8%) | 88/106 when it was new |
| Held out, since used for tuning | 111/116 (95.7%) | 104/116 when it was new |
| Tuning set | 231/234 (98.7%) | Not evidence of accuracy: the search was adjusted on these |
| Golden set | 27/28 | The miss needs a judgment paragraph on electronic certificates |
| "What is the punishment for…" | 40/40 | The punishment is found with the offence |

The final check was run once, on 23 December 2026 and before the fuller CrPC, IPC and two older judgments were added, on 100 questions written before the last change to the search. That change (weighing how close each match is, not only its rank) moved the right section into the first five for 73 questions, up from 69. The right section came first for 45, the same as before. The app therefore lists all five and asks the reader to pick.

These questions score lower than earlier sets because they are phrased the way people talk, such as "paid online for a laptop and the seller sent a brick" (cheating). The same author wrote every set, so questions from real students may score differently.

## Questions from readers

Under the law it shows, the app asks which section was right. If the reader agrees to share, `POST /feedback` saves the question (emails and long numbers removed), the sections shown, the pick, the day and the library version. `GET /feedback` returns them to the owner and stays closed until `NYAYA_ADMIN_API_KEY` is set. Picks are kept in the SQLite file at `NYAYA_DB_PATH`, so on a host without a permanent disk, copy them out before each deploy.

To repeat it from the repository root: `python -m evals.run_search_eval --split final`.

---
