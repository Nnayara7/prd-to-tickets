# Reliable webhook delivery

## Background
Payflow sends webhooks to customers when payments change state. Today a failed
delivery is lost: we try once and never retry. Support gets about 40 tickets a
week from customers who missed events.

## Goal
No event is lost because a customer endpoint was briefly unavailable, and customers
can see and fix delivery problems themselves.

## Requirements
- Failed deliveries (timeouts, connection errors, 5xx responses) are retried with exponential backoff.
- 4xx responses other than 429 are not retried.
- Retries stop after a reasonable time and the event is marked as failed.
- Every delivery attempt is logged with timestamp, response status, latency and the first 1 KB of the response body.
- Customers see a deliveries page in the dashboard with the attempts for each event, filterable by status and endpoint.
- Customers can manually replay any event from the deliveries page.
- An endpoint that fails continuously for 3 days is disabled and the account owner is emailed.
- Every webhook includes a signature header so customers can verify it came from Payflow.

## Non-functional
- Delivery workers must sustain 2,000 deliveries per second.
- Events for the same endpoint are delivered in the order they were created.
- Delivery logs are kept for 30 days.

## Out of scope
- Customer-configurable retry policies.
- Delivery over channels other than HTTPS.
