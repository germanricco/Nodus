-- Chilean pesos have no cents, but before 1.9 an amount typed with cents kept them and a
-- purchase in installments was split to the cent. Every amount in pesos becomes whole, as
-- the screens already showed it: the cents are cut (integer division cuts toward zero),
-- and what would become zero is one peso, since the tables refuse a zero amount.

-- A purchase in installments: its total is cut, then split again in whole pesos, with
-- what does not divide evenly on the first installment.
CREATE TEMP TABLE whole_plans AS
SELECT p.id, p.count, MAX(p.total_cents / 100 * 100, p.count * 100) AS total_cents
FROM installment_plans p
WHERE (SELECT MIN(a.currency) FROM transactions t JOIN accounts a ON a.id = t.account_id
       WHERE t.installment_plan_id = p.id) = 'CLP'
  AND (p.total_cents % 100 <> 0 OR EXISTS (
       SELECT 1 FROM transactions t WHERE t.installment_plan_id = p.id
                                      AND t.amount_cents % 100 <> 0));

UPDATE installment_plans
SET total_cents = (SELECT w.total_cents FROM whole_plans w WHERE w.id = installment_plans.id)
WHERE id IN (SELECT id FROM whole_plans);

UPDATE transactions
SET amount_cents = (
    SELECT CASE WHEN transactions.installment_number = 1
                THEN w.total_cents - (w.count - 1) * (w.total_cents / (w.count * 100) * 100)
                ELSE w.total_cents / (w.count * 100) * 100 END
    FROM whole_plans w WHERE w.id = transactions.installment_plan_id)
WHERE installment_plan_id IN (SELECT id FROM whole_plans);

DROP TABLE whole_plans;

-- Every other movement in an account in pesos.
UPDATE transactions
SET amount_cents = MAX(amount_cents / 100 * 100, 100)
WHERE amount_cents % 100 <> 0
  AND account_id IN (SELECT id FROM accounts WHERE currency = 'CLP');

UPDATE accounts
SET initial_balance_cents = initial_balance_cents / 100 * 100
WHERE currency = 'CLP' AND initial_balance_cents % 100 <> 0;

UPDATE value_adjustments
SET amount_cents = CASE WHEN amount_cents / 100 <> 0 THEN amount_cents / 100 * 100
                        WHEN amount_cents > 0 THEN 100 ELSE -100 END
WHERE amount_cents % 100 <> 0
  AND account_id IN (SELECT id FROM accounts WHERE currency = 'CLP');

UPDATE recurring_charges
SET amount_cents = MAX(amount_cents / 100 * 100, 100)
WHERE currency = 'CLP' AND amount_cents % 100 <> 0;

UPDATE goals
SET target_cents = MAX(target_cents / 100 * 100, 100)
WHERE currency = 'CLP' AND target_cents % 100 <> 0;
