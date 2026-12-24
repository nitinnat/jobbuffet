"""Invented messages with the kind each should read as. `first` was written before the rules in backend/messages.py and
`second` after them. A sample may also state what its action should hold: at and zone, or due (None: left for the user)."""

received = '2026-12-16T15:00:00+00:00'  # a Wednesday


def sample(name, kind, text, **more):
    return dict(name=name, kind=kind, text=text.strip(), subject='', sender='', received=received) | more


first = [
    sample('greenhouse_rejection', 'rejection', """
Hi Ada,

Thank you for your interest in Contoso and for taking the time to apply for the Senior Software Engineer, Search position. After careful consideration, we have decided to move forward with other candidates whose experience more closely matches our needs at this time.

We encourage you to keep an eye on our careers page for future openings.

Best regards,
Contoso Recruiting Team

** Please note: Do not reply to this email. This email is sent from an unattended mailbox. Replies will not be read.
""", sender='Contoso <no-reply@greenhouse.example>', subject='Contoso | Your application'),
    sample('greenhouse_confirmation', 'confirmation', """
Ada,

Thanks for applying to Fabrikam. Your application has been received and we will review it right away.

If your application seems like a good fit for the position we will contact you soon.

Regards,
Fabrikam

** Please note: Do not reply to this email. This email is sent from an unattended mailbox. Replies will not be read.
""", sender='no-reply@greenhouse.example', subject='Thank you for applying to Fabrikam'),
    sample('lever_confirmation_conditional', 'confirmation', """
Hi Ada,

We've received your application for Staff Machine Learning Engineer, Forecasting at Litware. Our team reviews every application by hand, which usually takes one to two weeks.

If you are not selected for this role, please don't be discouraged: we post new openings every month and would love to see you apply again.

Thanks,
The Litware Talent Team
""", sender='Litware <no-reply@hire.lever.example>', subject='Your application to Litware'),
    sample('ashby_interview_link', 'interview', """
Hey Ada,

Great news! The team really liked your background and we'd like to invite you to a 45 minute technical interview with one of our engineers.

Please use the link below to pick a time that works for you:
https://ashby.example/schedule/8f2c

Best,
Noor Haddad
Recruiting Coordinator, Proseware
""", sender='Noor Haddad <noor@proseware.example>', subject='Next steps with Proseware'),
    sample('workday_rejection', 'rejection', """
Dear Ada Example,

Thank you for your interest in the Senior Data Engineer, Pipelines (R-10482) position at Wingtip Toys. We regret to inform you that you have not been selected for this position.

We appreciate the time you invested in your application and wish you every success in your job search.

Sincerely,
Wingtip Toys Talent Acquisition

This is an automated message. Please do not respond.
""", sender='Wingtip Toys <wingtip@myworkday.example>', subject='Update on your application: Senior Data Engineer, Pipelines'),
    sample('scheduled_with_zone', 'interview', """
Hi Ada,

Confirming your interview with Marcus Bell, Engineering Manager, on Tuesday, January 5 at 2:00 PM ET. It will be a system design interview over Zoom: https://zoom.example/j/123

Let me know if anything changes.

Elena
""", sender='Elena Brooks <elena@woodgrove.example>', subject='Interview confirmation, Woodgrove Bank', at='2027-01-05T14:00', zone='America/New_York'),
    sample('moving_forward_with_you', 'interview', """
Hi Ada,

It was great talking last week. We decided to move forward with you! The next step is an onsite with four members of the team. What does your availability look like the first week of January?

Thanks,
Priya
""", sender='Priya Raman <priya@trey.example>', subject='Re: Trey Research', at=None),
    sample('office_closed', 'interview', """
Hi Ada, unfortunately our office is closed that day, can we do Thursday instead? Same time.

Thanks,
Owen
""", sender='Owen Clarke <owen@coho.example>', subject='Re: Interview with Coho Winery'),
    sample('rejection_other_role', 'unsure', """
Hi Ada,

Thank you for interviewing for the Staff Software Engineer, AI Agents role. We won't be moving forward with you for that position. However, the search team was impressed and we would like to invite you to interview for our Senior Software Engineer, Search Relevance opening.

Would you be open to that?

Maya Okafor
Fourth Coffee
""", sender='Maya Okafor <maya@fourthcoffee.example>', subject='Your interview with Fourth Coffee'),
    sample('new_above_old_rejection', 'interview', """
Hi Ada,

Good news, a spot opened up again and the hiring manager would like to meet you. Are you free for a 30 minute interview on Monday, December 21 at 11am PT?

Best,
Lena

On Tue, Dec 1, 2026 at 9:14 AM Lena Ortiz <lena@lucerne.example> wrote:
> Hi Ada,
>
> Unfortunately we have decided not to move forward with your application at
> this time.
>
> Best,
> Lena
""", sender='Lena Ortiz <lena@lucerne.example>', subject='Re: Lucerne Publishing', at='2026-12-21T11:00', zone='America/Los_Angeles'),
    sample('new_rejection_above_old_invite', 'rejection', """
Ada,

Thanks again for coming in last week. The panel enjoyed meeting you, but we've chosen another candidate for the role.

Wishing you the best,
Tom

-----Original Message-----
From: Tom Becker
Sent: Monday, December 7, 2026 10:02 AM
To: Ada Example
Subject: Onsite interview

Hi Ada, we are excited to invite you to an onsite interview on Thursday, December 10 at 10:00 AM CT.
""", sender='Tom Becker <tom@alpine.example>', subject='RE: Onsite interview'),
    sample('hackerrank', 'assessment', """
Hello Ada,

As the next step in our process for the Machine Learning Engineer, Ranking role, please complete the HackerRank assessment below. It takes about 90 minutes and must be submitted by Friday, January 8.

Start test: https://hackerrank.example/tests/abc

Good luck!
Humongous Insurance Recruiting
""", sender='Humongous Insurance <support@hackerrank.example>', subject='Coding assessment for Humongous Insurance', due='2027-01-08'),
    sample('takehome_days', 'assessment', """
hi ada! attaching the take-home we talked about. it should take 3-4 hours, please send it back within 5 days. shout if anything is unclear

jo
""", sender='Jo Park <jo@quillpoint.example>', subject='take-home', due='2026-12-21'),
    sample('offer_formal', 'offer', """
Dear Ada,

On behalf of Contoso, I am delighted to extend you an offer of employment for the position of Senior Software Engineer, Search. Your base salary will be $215,000 per year, with a target bonus of 10% and 4,000 RSUs.

Please review and sign the attached offer letter by January 6, 2027.

Sincerely,
Dana Whitfield
Director of Talent, Contoso
""", sender='Dana Whitfield <dana@contoso.example>', subject='Your offer from Contoso', due='2027-01-06'),
    sample('offer_casual', 'offer', """
Ada! Everyone loved you. We want to make you an offer: 195k base plus 0.4% equity. Can we jump on a call tomorrow so I can walk you through it?

Sam
""", sender='Sam Lin <sam@quillpoint.example>', subject='good news', due=None),
    sample('asks_times', 'reply', """
Hi Ada,

Thanks for getting back to me! Could you send over a few times that work for you this week or next? Happy to work around your schedule.

Best,
Vikram Shah
Corelight Staffing
""", sender='Vikram Shah <vikram@corelight.example>', subject='Re: Senior LLM Engineer'),
    sample('asks_details', 'reply', """
Thanks Ada. Before I send this to the team, could you tell me your salary expectations and whether you need sponsorship now or in the future?

Rohan
""", sender='Rohan Mehta <rohan@vertex.example>', subject='RE: Python role'),
    sample('linkedin_pitch', 'pitch', """
Hi Ada, I came across your profile and was impressed by your work on search. We're growing the platform team at Adatum and hiring a Staff AI Engineer, remote, $210k-$250k. Would you be open to a quick chat this week?

Kim Novak
Talent Partner at Adatum
"""),
    sample('agency_pitch', 'pitch', """
Hello Ada,

Hope you are doing well. My client, a Series B startup in New York, is looking for a Founding AI Engineer. $180k - $210k plus equity, hybrid 3 days.

If interested please share your updated resume and a good time to connect.

Regards,
Rahul Verma
Brightpath Staffing
""", sender='Rahul Verma <rahul@brightpath.example>', subject='Founding AI Engineer - New York - Fulltime'),
    sample('pitch_describes_process', 'pitch', """
Hi Ada,

I'm Jordan, a recruiter at Van Arsdel. We are hiring a Senior ML Platform Engineer in San Francisco. The process is a recruiter call, a take-home assessment and an onsite interview, and we usually make an offer within two weeks.

Interested in learning more?

Jordan Reyes
""", sender='Jordan Reyes <jordan@vanarsdel.example>', subject='Senior ML Platform Engineer at Van Arsdel'),
    sample('footer_words', 'confirmation', """
Dear Applicant,
Your application for Software Engineer, Search Infrastructure was submitted successfully. You can check its status at any time in Candidate Home.
Tailspin Toys Human Resources
CONFIDENTIALITY NOTICE: This e-mail and any attachments are intended only for the addressee. If you are not the intended recipient, unfortunately you may not use, copy or disclose it. Nothing in this message is an offer or acceptance of a contract.
Tailspin Toys is an equal opportunity employer and does not discriminate in interviews, offers or assessments.
""", sender='Tailspin Toys <tailspin@myworkday.example>', subject='Application received'),
    sample('html_text_rejection', 'rejection', """
Northwind Traders\u00a0\u00a0
View in browser
\u200b
Hi Ada,\u00a0
Thanks for giving us the chance to consider you for Senior Machine Learning Engineer, Search. We\u2019ve reviewed your r\u00e9sum\u00e9 and\u00a0unfortunately we won\u2019t be progressing your application on this occasion.
Follow us on LinkedIn | Privacy policy | Unsubscribe
\u00a9 2026 Northwind Traders. 1 Example Street
""", sender='Northwind Traders Careers <careers@northwindtraders.example>', subject='Your application with Northwind Traders'),
    sample('nonnative_interview', 'interview', """
Dear Ada,

I am writing you regarding to your candidature for the Backend position. We have interest to know you better and we would like to make with you a first interview by video. It is possible for you the 7th of January at 15:00 CET?

Cordially,
Luc Moreau
Alpine Ski House
""", sender='Luc Moreau <luc@alpineski.example>', subject='Interview', at='2027-01-07T15:00', zone='Europe/Berlin'),
    sample('nonnative_rejection', 'rejection', """
Hello Ada,

we thank you for your time and the interesting conversation. After internal discussion we must inform you that we can not consider you further for the position, because an other candidate fits better.

We wish you all the best for your future,
Jonas Weber
""", sender='Jonas Weber <jonas@trey.example>', subject='Your application at Trey Research'),
    sample('short_rejection', 'rejection', "Hi Ada, thanks for your patience. We ended up going with someone else for this one. Best of luck out there! - Sam", sender='Sam Lin <sam@quillpoint.example>'),
    sample('reschedule_moved', 'interview', """
Hi Ada,

I'm so sorry, Marcus is out sick. We need to move your interview from Thursday, December 17 to Tuesday, December 22 at 3:30pm EST. Does that still work?

Elena
""", sender='Elena Brooks <elena@woodgrove.example>', subject='Rescheduling your interview', at='2026-12-22T15:30', zone='America/New_York'),
    sample('calendar_invite', 'interview', """
Invitation: Recruiter Screen - Ada Example / Humongous Insurance
When: Mon Jan 4, 2027 10am - 10:30am (PST)
Where: https://meet.example/xyz
Organizer: recruiting@humongous.example
""", sender='recruiting@humongous.example', subject='Invitation: Recruiter Screen @ Mon Jan 4, 2027 10am - 10:30am (PST)', at='2027-01-04T10:00', zone='America/Los_Angeles'),
    sample('newsletter', 'other', """
12 new jobs for "machine learning engineer"

Senior ML Engineer, Contoso, Remote
ML Engineer, Fabrikam, New York, NY
AI Engineer, Litware, Seattle, WA

See all jobs
You are receiving this because you created a job alert. Unsubscribe
""", sender='Job Alerts <alerts@jobs.example>', subject='12 new jobs for you'),
    sample('security_code', 'other', """
Copy and paste this code into the security code field on your application:

7K2MQ9

After you enter the code, resubmit your application.
""", sender='no-reply@greenhouse.example', subject='Security code for your application to Contoso'),
    sample('peer', 'other', """
Hey Ada,

Good to see you at the meetup last week. Here are the slides I mentioned: https://slides.example.com/d/agents-in-prod

Cheers,
Ana Ruiz
"""),
    sample('on_hold', 'unsure', """
Hi Ada,

Quick update: we've had to put the Senior Software Engineer, Evals role on hold while we finalize next year's budget. I'll be in touch as soon as I know more.

Noor
""", sender='Noor Haddad <noor@proseware.example>', subject='Update on the role'),
    sample('applied_and_recruiter_call', 'interview', """
Hi Ada,

Thank you for applying to the Senior Applied AI Engineer, Assistants role at Fabrikam! I'm a recruiter on the team and I'd love to set up a 30-minute phone screen to learn more about your background. You can grab a slot here: https://calendly.example/fabrikam/30

Talk soon,
Grace Kim
""", sender='Grace Kim <grace@fabrikam.example>', subject='Fabrikam phone screen'),
    sample('still_reviewing', 'reply', """
Hi Ada,

Just a quick note to say we haven't forgotten about you. The team is still reviewing and I expect to have an update early next week.

Thanks for your patience,
Tom Becker
""", sender='Tom Becker <tom@alpine.example>', subject='Re: Staff Machine Learning Engineer, Forecasting'),
    sample('position_filled', 'rejection', """
Dear Ada,

The position of Senior Machine Learning Engineer, Pricing, for which you applied, has now been filled. We will keep your details on file and may contact you about other roles in the future.

Kind regards,
HR Department, Humongous Insurance
""", sender='hr@humongous.example', subject='Your application'),
    sample('interview_two_slots', 'interview', """
Ada, next up is the technical round with our staff engineers. We can offer Wednesday Jan 6 at 1pm PT or Thursday Jan 7 at 10am PT. Which do you prefer?

Kim
""", sender='Kim Novak <kim@adatum.example>', subject='Re: Adatum next round', at=None),
    sample('withdrawal_ack', 'reply', """
Hi Ada,

Thanks for letting us know. I'm sorry to hear you've decided not to move forward with the process, and I've withdrawn your application. Best of luck!

Grace
""", sender='Grace Kim <grace@fabrikam.example>', subject='Re: Withdrawing my application'),
]

second = []
