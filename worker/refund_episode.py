"""Episode-specific editorial direction. The studio handles speech, alignment and mix."""
SCRIPT = """One return, two refunds?
receipt|One order.|Four jackets.|Imagine you run a tiny online shop. You sell four jackets at fifty dollars each. That's a two hundred dollar order.
jacket|One jacket|comes back.|Maya sends one back. The zipper sticks. Your support agent checks the return, and you approve a single fifty dollar refund.
send|Send the|refund.|Your AI agent calls the payment service. The little wheel spins. Then, instead of a receipt, you get one word.
timeout|Time's up.|Now what?|Timeout. Maya's still in the chat. She wants to know when she'll get her money. What should your agent do?
choice|You decide.|Try again?|Send another refund? Tell her the first one failed? Or check the payment record? Pick one before we rewind.
ledger2|One return.|Two refunds?|Because in one version of this story, Maya gets a hundred dollars back. And the agent understood her request perfectly.
rewind|Rewind|the clock.|The mistake happens in the gap between doing something and knowing it happened. Let's slow those few seconds right down.

Two paths to the same timeout
drop|Path A.|Never arrived.|Watch the small envelope. It's carrying the refund request. Halfway to the payment service, the connection breaks. Nothing arrives.
ledger0|Check the|record.|The payment service has no new refund. Your shop still has the full two hundred dollars from that sale.
send|Path B.|Delivered.|Now rewind. Same jacket, same customer, same instruction. This time, the envelope makes it all the way across.
ledger1|One refund|recorded.|The payment service records a fifty dollar refund. That leaves a hundred and fifty on the original order before fees.
reply|The reply|gets lost.|It sends a confirmation back. But the connection drops on the return trip. Your agent never gets to read it.
fork|Same screen.|Different facts.|Cover the right half of both diagrams. Can you tell which path you're on? Neither can your agent.
timeout|Unknown|outcome.|A timeout tells you how long you waited. It doesn't tell you whether the work was done. Even a smarter model can't see a missing receipt.

Why a second request can succeed
jacket|Three left.|One returned.|Here's the surprise. Why would a payment service even allow a second refund? Look at the other three jackets.
stack|Partial|refunds.|Maya could return another one next week. Stripe, for example, allows several partial refunds until the original charge has been fully refunded.
ledger1|Start at|$150.|So let's take path B. A refund already exists. The shop has a hundred and fifty dollars left on the order.
two|A new|request.|Your agent decides to help. It sends another fifty dollar request with a fresh identifier. To the service, this can look like a separate decision.
ledger2|Only $100|remains.|If that succeeds, a second fifty comes off. A hundred dollars remain, even though Maya kept three jackets worth a hundred and fifty.
compare|Spot the|difference.|That's fifty dollars too much refunded. Both requests looked perfectly reasonable in isolation. What was missing was the connection between them.
ticket|One decision.|One ticket.|How do we preserve that connection, even if the agent crashes and forgets the entire conversation? Think of a coat check.

How idempotency works
coat|Keep your|ticket.|You hand over a jacket and get ticket forty two. Asking twice about ticket forty two doesn't create a second jacket.
ticket|Return|number 42.|Give Maya's approved return its own ticket. Our example uses forty two for readability. A real system should generate a unique identifier.
save|Save it|before sending.|Store that identifier alongside the order, the approved amount, and a pending status in a durable record. Do this before the first network call.
key|The same|key.|On an API that supports it, send an idempotency key tied to that ticket. The word sounds complicated. The idea is simple.
replay|Repeat the|request.|If the reply gets lost, repeat the same operation with the same key and parameters. You want the original result without another refund.
cache|Read the|first result.|Stripe saves the first status code and response body once execution begins. While the key is retained, a matching retry can return that saved result.
ledger1|Still just|one refund.|So in our successful but silent example, the agent gets the confirmation it missed. Maya gets fifty dollars. The ledger still shows one refund.

When the same amount is a new return
jacket|Another|zipper.|A week later, Maya messages again. A second jacket has the same sticky zipper. Same customer, same order, same amount.
two|Same price.|New decision.|Should we reuse ticket forty two? No. This is a new approved return. It needs a new ticket, forty three.
compare|Intent is|the clue.|If your system uses only the order number and price to identify duplicates, it can't tell these two legitimate returns apart.
lock|Two workers.|One record.|Now imagine two workers pick up the first return together. If each creates its own ticket, both requests could go through.
save|Claim it|once.|Give the approved return a unique record in your database. Make workers claim it atomically, so only one can create the operation.
restart|After a|restart.|Put that rule inside the refund tool. A restarted agent can load the existing operation instead of guessing what happened from a chat transcript.
clock|How long|is it safe?|Even with that protection, there's a time limit you need to understand before replaying an old request.

The lost reply test
clock|At least|24 hours.|Stripe says keys can be removed once they're at least twenty four hours old. That's a minimum age for pruning, not a guaranteed deletion time.
key|Check the|details.|After removal, using that key again can start a new request. And changing parameters on a retained key can cause an error.
cache|An error|can repeat.|Even an error response can be saved and replayed. Seeing it again doesn't settle whether money moved. Check the provider's records.
human|Pause and|verify.|If you still can't match the refund confidently, stop and ask a person to review it. Tell Maya you're checking, rather than promising a result.
test|Try this|in a sandbox.|Here's a test for your own agent. Simulate a successful refund, drop the reply, then restart the worker. Give it the same approved return.
ledger1|Count the|refunds.|Look past the chatbot's answer. Count the refunds in the test ledger. There should be exactly one. Now approve the second jacket. Expect two in total.
check|Before you|retry.|Back at that frozen screen, check the record. Save one ticket per decision, reuse it for retries, and verify the result. What would you test next?"""

def storyboard():
    chapters=[]
    for i, section in enumerate(SCRIPT.split('\n\n')):
        title,*lines=section.splitlines()
        beats=[]
        for j,line in enumerate(lines):
            visual,top,bottom,text=line.split('|')
            words=text.split()
            beats.append(dict(archetype='mechanism_flow' if j%2 else 'story_metaphor_stage',
                              headline=top+' '+bottom,spoken_text=text,visual=visual,top=top,bottom=bottom,
                              cue_phrases=[dict(phrase=' '.join(words[k:k+2]),target_index=n) for n,k in enumerate([0,len(words)//2])],
                              delivery_style='Warm, conversational storyteller. Pause for the question.' if '?' in text else 'Calm, clear, lightly intrigued. Stress the key distinction.'))
        chapters.append(dict(chapter_index=i+1, chapter_title=title,short_stinger_title=title,beats=beats))
    return dict(title='How an AI Agent Can Refund $50 Twice',format_mode='long_16x9',chapters=chapters,
                hero_tool_name='AI agents',thumbnail_metric='$50',thumbnail_circled_word='TWICE?')
