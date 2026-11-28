# The Day-Ahead Game

You are a trader on a synthetic power market. Each day a day-ahead auction sets a price for every hour of the
next day, based on imperfect forecasts of wind, sun, demand and plant availability. What actually happens sets
the realised price.

**Predict how far the day-ahead price will be from the realised price, and trade that gap.**

## A round = one delivery day

1. **Briefing.** Everything public before the auction closes: forecasts, outage notices, fuel and carbon prices,
   past rounds.
2. **Orders.** Limit orders per hour: buy up to *X* MW at or below *p*, or sell up to *X* MW at or above *p*.
3. **Auction.** Your orders compete with the market's bids. You may be filled fully, partly or not at all.
4. **Settlement.** The day plays out and your position is settled at the realised price.

```
P&L = energy (MWh) x (realised price - day-ahead price)
```

## The setup

You can download about two years of history when the first round starts. During the game, rounds follow each
other on a fixed clock: your program, running on your own laptop, fetches the briefing through the API, submits
orders before the deadline and reads back its results.

## The market

- **Auction.** Consumers, producers and players submit bids and asks. The clearing price is where the supply and
  demand curves meet, and every cleared participant receives it. Your orders are part of the curves, so large
  ones can shift the price.
- **Resolution.** The auction is hourly, settlement is every 15 minutes. The realised hourly price is the average
  of its four 15-minute prices.
- **Supply.** Solar and wind bid around zero (possibly negative), nuclear slightly positive, other thermal well
  above, driven mostly by commodity prices.
- **Demand.** Most load is inflexible and bids the maximum price. Some is flexible and bids lower.
- **Settlement.** Energy must be physically delivered, and keeping the grid balanced has a cost. Your orders are
  not physically delivered, so they can affect it. The exact rules are not disclosed; working them out is part
  of the challenge.

## The data

**History.** About two years of the market at hourly and 15-minute resolution: the forecast runs of every
provider, what actually happened (generation, inflexible load, available thermal capacity), day-ahead and realised
prices with each auction's supply and demand curves, and the outage notices and fuel and carbon quotes as they were
published. It comes from the market without any team in it.

**Live (API).** Each briefing holds only what was known at the gate; results and past rounds are released as the
days play out.

- **Solar and wind:** forecast and realised potential output (not necessarily what is dispatched).
- **Load:** forecast and realised inflexible load only (the part that bids the maximum price).
- **Outages:** planned and unplanned ones occur; announced ones are shown in the briefing.

There are several independent forecast providers, not equally good and not equally good everywhere.

## Scoring

Total P&L in EUR over the whole period.
