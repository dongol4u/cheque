# Cheque App Design

## Goal and Platform

The `cheque` app manages incoming and outgoing cheques on Frappe v16 and ERPNext v16 from creation through final settlement or closure, with accounting integration and a complete audit trail.

## Core Architecture

- **Cheque** is an independent, submittable document and the central lifecycle aggregate.
- **Cheque Voucher is removed** from the initial release.
- **Cheque Movement** is the immutable audit trail for registration and every status movement.
- All lifecycle changes go through the server-side **Transition Service**. Direct status edits are prohibited.
- The **Accounting Service** automatically creates and submits Journal Entries for accounting-relevant transitions.
- The **Movement Service** records a transition only after its required Journal Entry is submitted successfully.
- Services never make manual database commits.
- `ignore_permissions=True` is not used normally. Any exceptional internal use requires narrow scope, written justification, and dedicated tests.

## DocTypes

### Cheque

A submittable document containing cheque number, direction, company, party, amount, currency, dates, bank information, current status, current holding account, closure state, latest Journal Entry, Journal Entry count, movement count, replacement reference, source reference, and remarks.

Drafts are editable. Submission registers the cheque and atomically creates any required initial Journal Entry and first movement. After submission, identity and financial fields are immutable; controlled lifecycle fields may be changed only by the Transition Service.

### Cheque Movement

An immutable record containing cheque, sequence, action, from and to statuses, posting and effective dates, debit and credit accounts, company Bank Account, generated Journal Entry, amount and party snapshots, reason, remarks, user, and timestamp.

Normal roles cannot edit, rename, cancel, or delete movements.

### Cheque Company Settings

One record per company containing:

- Default Notes Receivable Account
- Default Under Collection Account
- Default Notes Payable Account
- Default Due Notes Payable Account
- Default Cost Center
- Optional incoming and outgoing company Bank Accounts
- Optional Finance Book and Journal Entry naming series
- Controlled accounting options

Configured accounts must belong to the company, be active ledger accounts, and satisfy ERPNext account-type and currency rules.

## Lifecycle

### Incoming

`Draft -> Registered -> Deposited -> Cleared`

Additional controlled paths include Deposited to Returned, Returned to Redeposited, Replaced, or Returned to Party, and Registered to Cancelled. Final states are protected from further changes.

### Outgoing

`Draft -> Registered -> Delivered -> Presented -> Cleared`

Additional controlled paths include cancellation before settlement, Presented to Returned, Returned to Replaced or Cancelled, and Stopped when approved stop-payment rules are implemented.

## Accounting Flows

Accounts are resolved only from validated company settings, the cheque's current holding account, the selected company Bank Account, or ERPNext party-account resolution. Clients cannot supply arbitrary debit or credit accounts.

### Incoming Cheques

| Event | Debit | Credit |
| --- | --- | --- |
| Registration | Notes Receivable | Customer Receivable |
| Deposit | Notes Under Collection | Notes Receivable |
| Clearance | Bank GL Account | Notes Under Collection |
| Return after deposit | Notes Receivable | Notes Under Collection |
| Redeposit | Notes Under Collection | Notes Receivable |
| Return to customer | Customer Receivable | Notes Receivable |
| Endorsement, if enabled later | Supplier Payable | Notes Receivable |

### Outgoing Cheques

| Event | Debit | Credit |
| --- | --- | --- |
| Registration | Supplier Payable | Notes Payable |
| Delivery | No Journal Entry | No Journal Entry |
| Presentation | Notes Payable | Due Notes Payable |
| Clearance | Current Notes Payable Account | Bank GL Account |
| Cancellation before settlement | Current Notes Payable Account | Supplier Payable |

Corrections use explicit reversing Journal Entries and new movements. Historical Journal Entries and movements are never rewritten.

## Service Coordination

1. The Transition Service checks permissions, locks and reloads the Cheque, validates its persisted state and requested transition, validates transition inputs, and resolves the transition rule.
2. The Accounting Service loads company settings; resolves party, bank, and ledger accounts; validates company, currency, posting date, and accounting period; creates a balanced Journal Entry with normal permissions; and submits it.
3. After successful accounting, the Movement Service creates the immutable Cheque Movement linked to the submitted Journal Entry.
4. The Transition Service updates status, current holding account, latest Journal Entry, Journal Entry count, movement count, and closure fields.
5. A non-accounting transition still creates a movement but no Journal Entry.

Server-side validation enforces direction-specific transitions, final-state protection, required inputs, positive amounts, valid dates, company and bank ownership, duplicate rules, account validity, replacement consistency, direct-edit prevention, permissions, and concurrency safety. JavaScript is never a security boundary.

## Atomic Failure Behavior

The required order is:

`validate -> create Journal Entry -> submit Journal Entry -> create Movement -> update Cheque -> request commit`

Services never call `frappe.db.commit()`. If Journal Entry creation or submission, Movement creation, or Cheque update fails, the exception propagates and Frappe rolls back the entire request. The old cheque status remains, no movement is finalized, counters do not change, and no generated Journal Entry remains committed.

## UI, Workspace, and Reports

The form displays direction, status, accounting links, movement history, and server-provided transition actions. Transition dialogs request only inputs needed by the selected transition.

The workspace provides Incoming, Outgoing, Outstanding, Upcoming, Returned, and Closed views, plus Settings and Reports. Initial reports cover outstanding and overdue cheques, returned cheques, movement history, closed cheques, and accounting reconciliation.

## First Implementation Phases

1. Finalize statuses, transition and accounting matrices, duplicate rules, and currency policy.
2. Create and validate Cheque Company Settings.
3. Create Cheque and Cheque Movement with roles and permissions.
4. Implement movement immutability and direct-status-edit protection.
5. Implement transition rules and Transition Service.
6. Implement Accounting Service and registration accounting.
7. Implement Movement Service and atomic orchestration.
8. Implement and test incoming accounting flows.
9. Implement and test outgoing accounting flows.
10. Add concurrency, rollback, permission, and GL integration tests.
11. Add form actions, workspace, reports, and documentation.
12. Verify clean-site installation and migration behavior on Frappe/ERPNext v16.
