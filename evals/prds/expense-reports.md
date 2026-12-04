# Team expense reports

## Background
Small companies using Ledgerly track employee expenses in spreadsheets and email.
Finance teams spend two days every month chasing receipts and approvals.

## Goal
Let employees submit expenses and managers approve them inside Ledgerly, so that
month-end close takes hours instead of days.

## Users
- Employee: submits expenses.
- Manager: approves or rejects their direct reports' expenses.
- Finance admin: configures policy and exports approved expenses.

## Requirements
- Employees can create an expense with amount, currency, date, category and a note.
- Employees attach a receipt photo or PDF to every expense.
- Expenses under $25 do not need a receipt.
- Employees group expenses into a report and submit it for approval.
- Managers see pending reports from their direct reports and approve or reject each one with a comment.
- Managers should approve reports quickly.
- Rejected reports go back to the employee, who can edit and resubmit them.
- Finance admins set a per-category monthly limit; expenses over the limit are flagged to the manager.
- Finance admins export approved expenses for a date range as CSV.
- Every state change on a report (submitted, approved, rejected, exported) is recorded with who did it and when.

## Non-functional
- Receipts are stored encrypted and are only visible to the employee, their manager and finance admins.
- The pending-reports list loads in under 1 second for managers with up to 50 direct reports.

## Out of scope
- Corporate card integration.
- Reimbursement payouts.
- Mobile apps (the web app must work on mobile browsers).
