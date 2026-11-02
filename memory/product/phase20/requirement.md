# Phase 20: Admin delete clients and leads
Version: phase-20

Goal: the admin can remove a client or a lead from the portal and the database on purpose, safely, with a 30-day undo, and permanently when needed (e.g. a privacy request). This is the only allowed way production data is removed, and only by an explicit admin action.

## Functional requirements
- REQ-1000 [always] Admin client detail and each Clients list row shall have "Delete client"; Admin Leads rows and lead detail shall have "Delete lead"; Leads list shall support selecting several leads and deleting them together; Anonymous attempts can be deleted too.
- REQ-1001 [event] Before deleting, the system shall show exactly what will be removed (account, tool data per tool with counts, leads and touchpoints, inbox items, connect addresses, sales/payment records kept or removed) and require typing the client's email (or "DELETE" for bulk leads) to confirm.
- REQ-1002 [always] Delete shall be a soft delete: everything moves to the existing 30-day trash, the client can no longer sign in, their widget and forwarding addresses stop working, and the admin sees "Restore" for 30 days. After 30 days, the trash is purged permanently (interpreted).
- REQ-1003 [optional] Where the admin chooses "Delete permanently now" (for privacy requests), the system shall erase the records immediately with no restore, after a second typed confirmation "PERMANENTLY DELETE".
- REQ-1004 [unwanted] If the client has an active, past-due or cancellation-pending paid Stripe subscription, then delete shall be blocked with "This client still has paid tools. Cancel their subscriptions first." and a "Cancel their subscriptions now" button (cancels immediately in Stripe, no refund, with its own confirmation) (interpreted).
- REQ-1005 [always] Payment and sale records needed for accounting shall be kept, with the person's name and email replaced by "Deleted client" when permanently deleted; KPIs and the Sales strip totals stay correct (interpreted).
- REQ-1006 [always] Deleting a client shall also delete that person's lead entry unless the admin unticks "Also delete their lead record"; deleting a lead shall never delete a client account.
- REQ-1007 [always] The owner admin account cannot be deleted.
- REQ-1008 [always] Every delete, restore and permanent delete shall be logged in the safety log with admin, time, what was removed, and counts; the Data safety card shall show these as intentional admin deletions, not as an unexpected drop.
- REQ-1009 [always] All delete endpoints are admin-only (401/403 otherwise).
- REQ-1010 [always] Deleting a client's lead records from a client's own Lead Follow-ups list is out of scope here (client-side lead delete stays as it is).
- REQ-1011 [always] American English, no em/en dashes, 390px clean.
- REQ-1012 [always] Admin shall be able to delete messages: a single message or a whole thread in the admin Messages area (client and admin conversations), plus contact form messages, with multi-select for bulk delete (interpreted: "messages" = the admin Messages tab threads and contact form messages).
- REQ-1013 [event] When the admin deletes a message or thread, it shall disappear for both the admin and the client, go to the 30-day trash with Restore, and be logged; it shall not affect any lead record or other data (interpreted).
- REQ-1014 [always] Deleting messages shall require a simple confirmation ("Delete this message?" / "Delete 4 messages?"), not a typed one.
- JRN-288: Admin deletes one message in a client thread, then a whole thread, then 3 contact messages together. expected: gone for admin and client, restorable from trash for 30 days, logged.

# Journeys
- JRN-280: Admin deletes a trial client. expected: preview of what will be removed, typed email confirm, client gone from Clients, cannot sign in, appears in trash with Restore.
- JRN-281: Restore within 30 days. expected: client, tool data, leads and addresses come back and work.
- JRN-282: Client with an active paid tool. expected: delete blocked with the message and "Cancel their subscriptions now".
- JRN-283: Delete permanently now. expected: second confirmation; records erased; payment records kept as "Deleted client"; Sales totals unchanged.
- JRN-284: Delete one lead and bulk delete 3 leads. expected: removed from Leads, restorable from trash for 30 days.
- JRN-285: Try to delete the owner admin. expected: not allowed.
- JRN-286: Client user calls a delete endpoint. expected: 403.
- JRN-287: Data safety card after a delete. expected: shows an intentional admin deletion entry, not a red unexpected drop.
