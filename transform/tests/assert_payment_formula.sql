-- Known-answer check for the amortization macro:
-- a $360,000 loan at 6.5% for 30 years is $2,275.44 a month.
select payment
from (select {{ monthly_payment(360000, 6.5, 360) }} as payment)
where abs(payment - 2275.44) > 0.01
