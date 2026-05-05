#!/usr/bin/env python3
"""
Event Simulator Script

Sends a sequence of order lifecycle events into a running workflow.
Usage: python simulate_order.py <run_id> [--scenario fast|payment_fail|delayed]
"""

import asyncio
import httpx
import argparse
import time

BASE_URL = "http://localhost:8000"

SCENARIOS = {
    "fast": [
        ("order_created",       {"note": "Order placed via website"},       0),
        ("payment_confirmed",   {"amount": 2499.99, "method": "credit"},   2),
        ("shipment_created",    {"tracking": "TRK-001", "carrier": "FedEx"}, 4),
        ("delivered",           {"signed_by": "Alice J."},                  6),
    ],
    "payment_fail": [
        ("order_created",       {"note": "Order placed via mobile app"},    0),
        ("payment_failed",      {"reason": "Insufficient funds", "code": "DECLINE_001"}, 3),
        ("payment_confirmed",   {"amount": 149.99, "method": "paypal", "retry": True}, 8),
        ("shipment_created",    {"tracking": "TRK-002", "carrier": "UPS"}, 10),
        ("delivered",           {"signed_by": "Bob S."},                   12),
    ],
    "delayed": [
        ("order_created",       {"note": "Bulk order"},                     0),
        ("payment_confirmed",   {"amount": 899.99, "method": "bank"},       2),
        ("shipment_created",    {"tracking": "TRK-003", "carrier": "DHL"}, 4),
        ("shipment_delayed",    {"reason": "Weather disruption", "new_eta": "2024-12-20"}, 7),
        ("customer_message_received", {"message": "Where is my order??", "channel": "email"}, 9),
        ("shipment_delayed",    {"reason": "Customs hold", "new_eta": "2024-12-22"}, 12),
        ("delivered",           {"signed_by": "Carol W."},                 15),
    ],
    "refund": [
        ("order_created",       {"note": "Gift order"},                     0),
        ("payment_confirmed",   {"amount": 299.99},                         2),
        ("shipment_created",    {"tracking": "TRK-004"},                    4),
        ("delivered",           {"signed_by": "Dave M."},                   6),
        ("refund_requested",    {"reason": "Wrong item received"},          9),
    ],
}


async def send_event(client: httpx.AsyncClient, run_id: str, event_type: str, payload: dict):
    resp = await client.post(
        f"{BASE_URL}/api/runs/{run_id}/events",
        json={"event_type": event_type, "payload": payload},
        timeout=10,
    )
    resp.raise_for_status()
    print(f"  ✓ Sent: {event_type}")
    return resp.json()


async def main():
    parser = argparse.ArgumentParser(description="Order Event Simulator")
    parser.add_argument("run_id", help="Run ID to send events to")
    parser.add_argument("--scenario", choices=list(SCENARIOS.keys()), default="fast",
                        help="Event scenario to simulate")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="Speed multiplier (2.0 = twice as fast)")
    args = parser.parse_args()

    scenario = SCENARIOS[args.scenario]
    print(f"\n🚀 Order Event Simulator")
    print(f"   Run ID: {args.run_id}")
    print(f"   Scenario: {args.scenario} ({len(scenario)} events)")
    print(f"   Speed: {args.speed}x\n")

    async with httpx.AsyncClient() as client:
        # Verify run exists
        try:
            resp = await client.get(f"{BASE_URL}/api/runs/{args.run_id}")
            run = resp.json()
            print(f"   Order: #{run['order_id']} | Status: {run['status']}\n")
        except Exception as e:
            print(f"❌ Could not fetch run: {e}")
            return

        prev_delay = 0
        for event_type, payload, delay in scenario:
            wait = (delay - prev_delay) / args.speed
            if wait > 0:
                print(f"   ⏳ Waiting {wait:.1f}s...")
                await asyncio.sleep(wait)
            prev_delay = delay

            try:
                await send_event(client, args.run_id, event_type, payload)
            except Exception as e:
                print(f"  ✗ Failed to send {event_type}: {e}")

    print(f"\n✅ Scenario '{args.scenario}' complete!")
    print(f"   View run: http://localhost:3000/runs/{args.run_id}")


if __name__ == "__main__":
    asyncio.run(main())
