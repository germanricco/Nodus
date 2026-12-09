# What's new in Nodus

What each version brings, newest first. To update, click “Update” when Nodus tells you there's a new version: your data is kept. The versions before 1.10, when Nodus spoke only Spanish, are described in [CHANGELOG.md](CHANGELOG.md).

## 1.12.5 — 2026-12-09

- A payee's page and a tag's page show “Month by month”, like a category's: a bar per month with what you spent (or received, if it pays you) and the line of your average. Clicking a bar opens that month's transactions.
- Transactions groups movements by day: each day starts with “Today”, “Yesterday” or its date and what it left in pesos, so you see at a glance how each day went. Sorting by another column turns the list back into one.
- Changes in the window show instead of jumping: a new page fades in, the sidebar slides as it folds and unfolds, and Help opening or closing and the selection bar appearing fade in too. They never make you wait: the new page answers from the first moment. “Reduce animations”, in Settings, turns them off.
- With Nodus in English, “Send feedback” opens the form in English instead of the Spanish one.
- Updates come signed: before offering you a new version, Nodus checks that it was published by the person who makes Nodus, with a key that is not on GitHub. Should someone take over the project's page, they could not get you to install a version of their own.

## 1.12.4 — 2026-12-09

- “Check data”, in Settings → Your data, looks for records that break Nodus's rules (an incomplete transfer, installments that don't add up to the total, two accounts with the same name) and tells you where they are and how to fix them. It only looks: it changes nothing.
- Fix: an amount or a percentage no longer splits across two lines: in a narrow window, “-$772,689.15” moves whole to the next line instead of leaving “-$” alone at the end of one.
- Fix: error messages, “Check data” and the backup recovery message no longer leave an empty line under the title, and closing “Show details” brings the window back to its size.
- With a screen reader, each button says what it acts on: which folder it opens, which payment it records or which row the “⋯” menu belongs to (a subcategory also says its category, so two “Misc” are not confused), instead of the same name repeated across the screen.
- Fix: “Hide amounts” (the eye at the top) hides the amounts on every screen: all of Home, Transactions, Recurring, Budgets, Analysis, Payees, Tags, the axes and boxes of the charts and the notices in the bell. Percentages, bars and exchange rates stay visible; forms, where you type an amount on purpose, still show it.
- Fix: amounts in Chilean pesos saved with cents before version 1.9, though the currency has none, become whole pesos when you update, just as the screens already showed them. Purchases in installments are split again in whole pesos, so they add up to their exact total.
- Fix: “Other” and “Refunds” can change their color from “Edit”, like any category. Their name stays fixed, because Nodus uses them: “Other” receives the transactions of the categories you delete.
- The main figure of each screen (net worth on Home, an account's balance, what a goal has saved) reads at a glance: the cents are smaller, and how much it changed shows in a pill right under the figure, the same on Home, each account and each goal.

## 1.12.3 — 2026-12-07

- Fix: when you edit a movement without changing its amount, the balance under the account shows once, instead of “Balance: X → X”.
- Fix: when updating, Nodus stops downloading as soon as it receives more than the new version weighs, instead of filling the disk if the download came wrong.
- Fix: when exporting to CSV, a note or a name that starts with “=”, “+”, “-” or “@” opens in Excel as text, instead of running as a formula.
- Fix: with Nodus left open from one day to the next, the screens move to the new day by themselves: what is due today, what is overdue and the day's balance stay current without closing it.

## 1.12.2 — 2026-11-25

- Fix: the notice of a new version arrives even if your internet connection is shared with many people, as it is with many providers. Nodus no longer asks a GitHub service that limits requests per connection: it reads a small file that comes with each published version.

## 1.12.1 — 2026-11-25

- Fix: if Nodus could not check for a new version, for instance because GitHub was getting too many requests from your connection, it did not try again until the next time you opened it, and the update notice never came. Now it tries again on its own a while later and, while it stays open, checks every six hours.

## 1.12.0 — 2026-11-25

- Recording a transaction is quicker. The form fills in from top to bottom, with a larger amount, and an amount can be a calculation, such as 1,500+2,300 or 36000/3: you see the result as you type. Under the account you see its balance and how it ends up, and “Save and add another” (Ctrl+Enter) leaves the form ready for the next one. For what repeats, “Duplicate” copies a transaction and Ctrl+K offers “Repeat the last expense”.
- Each category has its page, like accounts: how much it added up to over the last year, month by month and by subcategory, with all its transactions. Categories shows how much each one added up to in the period you choose, with subcategories that fold and a search box, and “Merge with…” joins two categories that are the same.
- Budgets answers first how much you can still spend this month, and how much that is per day. Goals shows each goal as a card with what you saved, its bar and your pace.
- An account you keep but that isn't yours, such as a shared one, can stay out of your net worth with “Leave out of my net worth”: you keep it up to date, but it doesn't add to your totals or to your income and spending.
- Transactions reads better: each row says what it was, its category and its amount, always in the same column. A click on a column's title sorts by it, and a line above the list says what you are looking at and what it adds up to. Payees and Tags also sort by column and choose the period, and Payees separates those you pay from those who pay you.
- The interface looks more even and clearer: each screen shows what matters first, in large type; a click on a category, a payee or a tag always takes you to its page; and lists, charts and buttons look the same everywhere and fit a narrow window or one with Help open.
- Nodus can be used entirely with the keyboard: Ctrl+K finds any page, account or action, and there are shortcuts to record (Ctrl+N), search (Ctrl+F), go to each page (Ctrl+1 to Ctrl+9) and hide the amounts (Ctrl+H). It is also easier to use with a screen reader.
- Fix: in a narrow window, headers, buttons and tables no longer get cut off; a button no longer stays highlighted without touching the keyboard; hiding the amounts no longer moves the net worth chart; and “Last transaction” no longer shows an installment still to come.

## 1.11.0 — 2026-11-21

- Nodus comes to Linux as an AppImage: a single file that opens with a double click on almost any distribution, with nothing to install. It shows up in the applications menu, can open when you sign in and updates itself, as on Windows.
- Nodus has a typeface of its own, Source Sans 3, and looks the same on any computer. It's narrower than before, so lists show more text before cutting it with “…”, like each transaction's description. The hints under each option and the titles of the cards grew a little and are easier to read.
- On Home, Help opens on the list of topics, so you see at once everything it explains. On the other screens it still opens on the topic of that screen.

## 1.10.0 — 2026-11-18

- Nodus speaks English. Choose the language in Settings, under “Language”; it applies when Nodus restarts. Amounts and dates change along with the text: in English they're written “$1,234.56” and “11/18/2026”. The first time, Nodus opens in your Windows language; if you were already using it, it stays in Spanish.
- When you export to CSV, the column names and the separator follow the language, so the file opens correctly in your Excel.
- Fix: the Categories and Tags icons were swapped. Tags now shows a tag, and Categories the “#”.
