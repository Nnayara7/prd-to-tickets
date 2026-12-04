# Saved searches and alerts

## Background
Buyers on Nestfind run the same property search several times a week. Listings in
popular areas are gone within days, so buyers who check late miss them.

## Goal
Increase weekly returning buyers by 15% by telling buyers about new matching listings.

## Requirements
- Logged-in buyers can save the current search (filters and map area) with a name.
- Buyers can list, rename and delete their saved searches.
- Buyers on the free plan can have up to 3 saved searches.
- For each saved search, buyers choose instant alerts or a daily digest.
- Instant alerts are sent by email within 15 minutes of a matching listing being published.
- The daily digest is sent every morning and lists all new matches since the last digest.
- A listing is never sent twice for the same saved search.
- Every alert email has a one-click unsubscribe link that turns off alerts for that saved search only.
- Product analytics track saves, alerts sent, alert opens and clicks through to a listing.

## Non-functional
- Matching must handle 200,000 saved searches and 5,000 new listings per hour.
- Alert emails follow our existing email templates and pass accessibility checks.

## Out of scope
- Push notifications and SMS.
- Price-drop alerts on listings the buyer already saw.
