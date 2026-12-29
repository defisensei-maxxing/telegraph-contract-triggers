# How six Miners use a language model

Miners #6893 (contracts), #7040 (disruption cost), #7044 (invoices), #7069 (returns), #7070 (deliveries) and
#7071 (fares) answer with written rules first. When the rules say they could not read a question,
or (for the last five) when their answer skips a figure in it, the question goes to `gemini-3.5-flash-lite` on Google Cloud.

1. The model picks the kind of question and copies the words that fill each role, such as the rate or the due date.
   It is told not to answer or calculate.
2. `miner/reader.py` checks that every copied piece is in the question, and that no sum or date was passed over.
   For the five Miners after #6893, whose roles are in `miner/books.py`, it checks every other figure too.
3. Code reads the figures out of those words and works out the answer. The model never supplies a figure, a date or a verdict.
4. If the model fails, takes more than 4 seconds, or copies something that is not in the question, the rules' answer stands.

An answer reached this way carries `"read_by": "language model, checked and worked out in code"`.

## What we measured

### Contracts, 28 December 2026

30 new everyday contract questions, written by us and not used to tune either version before the run:

| | Right | Unclear | Wrong |
|---|---|---|---|
| Rules alone | 7 | 19 | 4 |
| Rules, then the reader | 20 | 6 | 4 |

The reader supplied 13 of those answers and all 13 were right. The 4 wrong ones came from the rules; the rules now return
`Unclear` for those kinds of question, and that change has not been measured on new questions.
Each call took 0.6 to 1.0 seconds and cost about USD 0.0006 at list price. This is our own test, not outside demand.

### The other five, 29 December 2026

Two tests, each on 80 everyday questions (16 for each Miner) written by us before the run and not used to tune any version before it.

First test: the rules alone got 18 right, 46 unclear and 16 wrong; with the reader it was 51, 13 and 16. The reader gave two of those
wrong answers and the rules gave 14. Of those 14, 12 left out a figure that was in the question, such as a refund, a second delay or
a time of day. So the reader is now also asked when the rules' answer skips a figure.

Second test, on 80 other questions, comparing the version before that change with the one after it:

| Miner | Rules alone: right, unclear, wrong | Reader, before the change | Reader, after the change |
|---|---|---|---|
| #7040 disruption cost | 8, 8, 0 | 12, 4, 0 | 12, 4, 0 |
| #7044 invoices | 1, 11, 4 | 7, 5, 4 | 11, 5, 0 |
| #7069 returns | 3, 12, 1 | 9, 6, 1 | 9, 6, 1 |
| #7070 deliveries | 7, 4, 5 | 10, 2, 4 | 12, 1, 3 |
| #7071 fares | 2, 10, 4 | 8, 5, 3 | 9, 5, 2 |
| All | 21, 45, 14 | 46, 22, 12 | 53, 21, 6 |

The model does not label every question the same way each time. Repeat runs gave 5 or 6 wrong after the change and 12 before it.
An earlier copy of this page said 21 and 52 right for the first test. The marking had counted a few "Unclear" answers as right
because they held the word "no", and that is corrected here.

After the second test the rules also learned "I'm on day 52" and "once a week has gone by". That change is not in the scores above.

The reader does not overrule a rules answer that decides the case with figures when the two disagree or when the reader's answer is vaguer.

## Running it

Off by default. Set `READER_KEY` (a Google Cloud key limited to `aiplatform.googleapis.com`) and `READER_URL`
(`https://aiplatform.googleapis.com/v1/projects/<project>/locations/global/publishers/google/models`).
`READER_DAILY_USD` caps the spending per day (default 1); after that the rules answer alone. After three faults in a row the
service rests for a minute. Tests: `python3 miner/test_reader.py`, which calls no model.
