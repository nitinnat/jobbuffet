-- what an application's offer adds to its pay (offers.py): bonus, sign-on, equity, vesting, hours and the place it would be lived on in
ALTER TABLE leads ADD COLUMN offer JSON TEXT;
