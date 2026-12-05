# 20 synthetic support tickets (fictional company "Kestrel Outdoor", fictional people).
# Hand labels: category + sentiment. Everything else in the answer key is derived from the written rules (RULES.md).
C = {
 "C01": ("Hannah Price", "free"), "C02": ("Tom Okafor", "business"), "C03": ("Lena Fischer", "enterprise"),
 "C04": ("Raj Mehta", "free"), "C05": ("Sofia Rossi", "business"), "C06": ("Ben Walsh", "enterprise"),
}
T = [
 ("T01","C01","Where is my parcel?","Hi, I ordered a tent last week (ORD-482913) and tracking hasn't moved since Monday. Any idea when it will arrive? Thanks","shipping","calm"),
 ("T02","C02","Charged twice","Hello, I've been charged twice for ORD-551204. Two payments of £189.99 went out on the same day. Please refund one of them.","billing","frustrated"),
 ("T03","C03","URGENT: checkout API down","Our integration to your checkout API has been returning 500 errors for the last two hours. This is costing us sales every minute. We need someone on this NOW.","technical","angry"),
 ("T04","C04","Return a jacket","I'd like to return a jacket that doesn't fit. Order ORD-300118. How do I get a returns label?","returns","calm"),
 ("T05","C05","Refund still not received","I returned three sleeping bags on ORD-772010 three weeks ago and I'm still waiting for my £640 refund. I've emailed twice already with no reply. Very disappointed.","returns","frustrated"),
 ("T06","C06","Totally unacceptable","This is the third time this quarter a bulk delivery has arrived damaged. ORD-918822 had 40 broken lantern units. I want a call from a manager today and a full credit of £2,350.","shipping","angry"),
 ("T07","C01","Can't log in","I reset my password but the login page keeps saying my details are wrong. Can you help?","account","frustrated"),
 ("T08","C02","Update billing address","Please update the billing address on our account to 14 Mill Lane, Leeds LS2 7HQ. No rush.","account","calm"),
 ("T09","C03","Invoice query ORD-640027","Could you send a VAT invoice for ORD-640027? Our finance team needs it for month end.","billing","calm"),
 ("T10","C04","Wrong item","I ordered a green rucksack (order ORD 204455) but got a blue one. Can you swap it?","returns","calm"),
 ("T11","C05","Missing parcel ORD-118274","The tracking for ORD-118274 says delivered but nothing arrived. Neighbours haven't got it either. Second time this has happened.","shipping","frustrated"),
 ("T12","C06","App crashes on sync","Since your update yesterday the stock sync app crashes every time our warehouse team opens it. Can someone look at this today please?","technical","frustrated"),
 ("T13","C01","Discount code not working","The code WINTER10 isn't being accepted at checkout. Is it still valid?","billing","calm"),
 ("T14","C02","Partial refund","We returned 2 of the 5 chairs on ORD-660391. You refunded £45 but it should be £90. Can you correct it?","billing","calm"),
 ("T15","C03","Furious about delays","ORD-701555 and ORD-701556 are both two weeks late with no updates. Your service has been appalling and we are reviewing our contract.","shipping","angry"),
 ("T16","C04","Close my account","Please close my account and delete my details. Thanks.","account","calm"),
 ("T17","C05","Damaged on arrival","The camping stove on ORD-845002 arrived with a cracked burner. I'd like a replacement or a refund of £74.50.","returns","calm"),
 ("T18","C06","Export to CSV fails","Exporting our order history to CSV gives an empty file. Not urgent but we need it by Friday.","technical","calm"),
 ("T19","C01","Refund amount","I was told I'd get $120 back for ORD-390071 but I can't see anything yet. When will it come through?","billing","frustrated"),
 ("T20","C02","Seriously?!","I've been on hold for 45 minutes about ORD-512990. The order shows cancelled but you've taken £1,180.00 from our account. Sort this out immediately.","billing","angry"),
]
