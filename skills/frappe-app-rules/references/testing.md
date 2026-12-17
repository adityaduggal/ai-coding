# Testing

## Write the test

- Test against a real site, not stub mocks.
- A new test class subclasses `frappe.tests.utils.FrappeTestCase`.
- `FrappeTestCase` commits before the class and rolls back after it. It does **not** roll back between test methods, so one method sees the rows of another. Use unique data, or clean up in `tearDown`.
- A `User` insert can commit, because the welcome mail is sent at once. The rollback does not remove committed rows. Set `send_welcome_email` to 0, and delete the user you made.
- A batch function gets a query guard: wrap the call in `assert_max_queries` (the app's docs name its module). Set the ceiling by the number of distinct queries, not by the number of rows.
- Each report gets a test that runs it as a user with a User Permission.

## Run the test

The user runs the tests. Give this command, with `SITE` from `.env`:

```sh
bench --site $SITE run-tests --skip-before-tests --skip-test-records --module <dotted.test_module>
```

- `--skip-before-tests`: without it the ERPNext `before_tests` hook deletes all Item Price, Leave Allocation, Leave Application and Salary Slip rows, and commits.
- `--skip-test-records`: without it Frappe creates test records on the site.
- `--module`, never `--doctype`.
