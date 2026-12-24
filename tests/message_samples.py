"""Invented messages with the kind each should read as. `first` was written before the rules in backend/messages.py,
`second` after them, and `third` and
`fourth` each after tuning for the ones before. Before tuning for it, the rules read 24 of 41 of `second` right (11 not sure,
6 wrong), 10 of 24 of `third` (8, 6) and 11 of 20 of `fourth` (5, 4). Expect about that on new wording, not the scores of
the test. The one false rejection was a real one that also offered another role. A sample may also state what its action should hold: at and zone, or due (None: left for the user)."""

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

second = [
    sample('ashby_rejection_soft', 'rejection', """
Hi Ada,

Thanks so much for the time you've spent with us over the past few weeks. It was a tough call, but after a lot of discussion we're not going to take things further at this stage.

I know this isn't the news you were hoping for. We'd be glad to stay in touch, and I'd encourage you to apply again next year.

All the best,
Noor
""", sender='Noor Haddad <noor@proseware.example>', subject='Proseware update'),
    sample('greenhouse_rejection_volume', 'rejection', """
Dear Ada,

Thank you for your interest in joining Adatum. We received a large number of applications for the Staff AI Engineer, Agents role, and unfortunately we are unable to move your application to the next stage.

Due to the volume of applications we cannot provide individual feedback.

Adatum People Team
""", sender='Adatum <no-reply@greenhouse.example>', subject='Adatum application update'),
    sample('rejection_after_onsite_feedback', 'rejection', """
Hi Ada,

I wanted to follow up on your final interview on Monday. Everyone enjoyed talking to you and the feedback on system design was strong. In the end the team felt another candidate had more hands-on experience with forecasting, so we will not be extending an offer.

Happy to share more detail on a call if that would be useful.

Best,
Elena
""", sender='Elena Brooks <elena@litware.example>', subject='Re: Final interview'),
    sample('rejection_terse_lowercase', 'rejection', "hey ada, team decided to pass. sorry! will ping you if something else opens up", sender='Jo Park <jo@quillpoint.example>', subject='re: update?'),
    sample('rejection_role_cancelled', 'rejection', """
Hello Ada,

I'm writing to let you know that due to a change in budget the Senior Software Engineer, Evals position has been cancelled, and we have stopped all interviews for it.

We're sorry for the inconvenience.

Kind regards,
Talent Acquisition, Coho Winery
""", sender='Coho Winery <coho@myworkday.example>', subject='Senior Software Engineer, Evals'),
    sample('rejection_nonnative', 'rejection', """
Dear Mrs. Example,

thank you very much for your application and your interest on our company. Unfortunately I have to tell you that we have decided for another applicant.

Please don't see this as a judgment of your qualification.

With friendly greetings
Sabine Vogel
""", sender='Sabine Vogel <s.vogel@lucerne.example>', subject='Your application as Data Engineer'),
    sample('rejection_old_interview_words', 'rejection', """
Hi Ada,

Thank you for taking the time to complete our technical assessment and to interview with the team. While we were impressed with your background, we have decided not to proceed with your candidacy for the Machine Learning Engineer, Ranking role.

Sincerely,
The Trey Research Hiring Team
""", sender='Trey Research Hiring Team <no-reply@ashby.example>', subject='Thank you from Trey Research'),
    sample('rejection_then_other_pitch', 'unsure', """
Hi Ada,

The Staff Software Engineer, AI Agents role has been filled, so we're closing out your application there. That said, a different team is looking for a Senior ML Platform Engineer and I think you'd be great. Want me to put you forward?

Grace
""", sender='Grace Kim <grace@fabrikam.example>', subject='Re: Fabrikam'),
    sample('confirmation_workday', 'confirmation', """
Dear Ada Example,

Thank you for submitting your application for the position of Senior Data Engineer, Pipelines at Alpine Ski House. We have successfully received your information. A member of our Talent Acquisition team will review your qualifications and contact you if there is a match.

You may log in to your Candidate Home account to view the status of your application.

Regards,
Alpine Ski House Talent Acquisition
""", sender='Alpine Ski House <alpine@myworkday.example>', subject='Thank You for Applying'),
    sample('confirmation_short', 'confirmation', "Your application was sent to Northwind Traders\n\nSenior Machine Learning Engineer, Search\nNorthwind Traders · Remote\nApplied on December 16, 2026", sender='Job site <jobs-noreply@jobs.example>', subject='Ada, your application was sent to Northwind Traders'),
    sample('confirmation_describes_process', 'confirmation', """
Hey there,

We got your application, thank you! Here is what happens next. A recruiter reads it within a week. If it looks like a match, we'll invite you to a phone screen, followed by a take-home assignment and an onsite interview. If we decide not to move forward, we'll let you know by email either way.

The Wingtip Toys team
""", sender='Wingtip Toys <no-reply@hire.lever.example>', subject='We got your application'),
    sample('confirmation_nonnative', 'confirmation', """
Good day,

We confirm the good reception of your application for the position AI Engineer. Our HR department will study your profile and will return to you in the best delays.

Best regards,
Van Arsdel France
""", sender='recrutement@vanarsdel.example', subject='Confirmation of reception'),
    sample('assessment_codesignal', 'assessment', """
Hi Ada,

You've been invited by Contoso to take the General Coding Assessment on CodeSignal.

You have 7 days to complete it. The link expires on December 23, 2026.

Begin: https://codesignal.example/invite/1

CodeSignal
""", sender='CodeSignal <no-reply@codesignal.example>', subject='Contoso has invited you to a coding assessment', due='2026-12-23'),
    sample('assessment_48_hours', 'assessment', """
Ada,

Thanks for chatting today. As mentioned, the next stage is a small take-home project: build a search endpoint over the attached CSV. Please aim to spend no more than three hours and return it within 48 hours of receiving this email.

Tom
""", sender='Tom Becker <tom@alpine.example>', subject='Take-home project', due='2026-12-18'),
    sample('assessment_vague_deadline', 'assessment', """
Hi Ada, here's the case study for the Pricing role. Have a look and send me your slides by the end of next week if you can.

Grace
""", sender='Grace Kim <grace@humongous.example>', subject='Case study', due=None),
    sample('assessment_nonnative', 'assessment', """
Dear candidate,

For continue the process we ask you to do a technical test. You will find it in attachment. Thank you to send us your solution before the 4 January.

Regards,
Luc Moreau
""", sender='Luc Moreau <luc@alpineski.example>', subject='Technical test', due='2027-01-04'),
    sample('interview_after_takehome', 'interview', """
Hi Ada,

The team reviewed your take-home and loved it. We'd like to bring you onsite to meet everyone. Could you do Friday, January 15 from 10am to 3pm PT at our Seattle office?

Kim
""", sender='Kim Novak <kim@adatum.example>', subject='Re: Take-home', at='2027-01-15T10:00', zone='America/Los_Angeles'),
    sample('interview_tomorrow', 'interview', """
Hi Ada - quick reminder about your call with our hiring manager, Marcus Bell, tomorrow at 1:30 PM CST. Dial-in is in the calendar invite.

Thanks!
Elena
""", sender='Elena Brooks <elena@woodgrove.example>', subject='Reminder: interview tomorrow', at='2026-12-17T13:30', zone='America/Chicago'),
    sample('interview_new_year', 'interview', """
Hello Ada,

Happy holidays! Your virtual onsite with Fourth Coffee is confirmed for Jan 6, 9:30 AM - 1:00 PM Pacific Time. An agenda will follow.

Maya Okafor
Fourth Coffee
""", sender='Maya Okafor <maya@fourthcoffee.example>', subject='Virtual onsite confirmed', received='2026-12-30T18:00:00+00:00', at='2027-01-06T09:30', zone='America/Los_Angeles'),
    sample('interview_wrong_weekday', 'interview', """
Hi Ada, confirming your technical interview on Tuesday, January 7 at 11:00 AM ET with Priya Raman.

Best,
Owen
""", sender='Owen Clarke <owen@trey.example>', subject='Technical interview', at=None),
    sample('interview_availability', 'interview', """
Hi Ada,

I'm pleased to say the hiring manager would like to proceed to a first interview. Please let me know your availability between January 11 and January 15 and I'll send an invitation.

Kind regards,
Sabine
""", sender='Sabine Vogel <s.vogel@lucerne.example>', subject='Data Engineer', at=None),
    sample('interview_cancelled', 'interview', """
Hi Ada,

Unfortunately I have to cancel tomorrow's interview, as two of the interviewers are travelling. I'll come back to you with new dates this week. Apologies for the short notice.

Noor
""", sender='Noor Haddad <noor@proseware.example>', subject='Tomorrow'),
    sample('interview_two_zones', 'interview', """
Ada, you're all set for the coding interview on Thursday 7 January, 5pm GMT / 12pm ET. We'll use CoderPad.

Thanks,
Rhys
""", sender='Rhys Evans <rhys@tailspin.example>', subject='Coding interview', at='2027-01-07T17:00', zone='UTC'),
    sample('interview_lunch_move', 'interview', """
Hey Ada! Would you mind if we pushed our chat back an hour on Friday? Something came up on my side, so 3pm instead of 2pm ET.

Sam
""", sender='Sam Lin <sam@quillpoint.example>', subject='Friday', at='2026-12-18T15:00', zone='America/New_York'),
    sample('interview_nonnative_move', 'interview', """
Hello Ada, sorry but Mr. Weber is sick this week, so we must put the interview to an other date. Is Monday 11 January at 14:30 CET good for you?

Jonas
""", sender='Jonas Weber <jonas@trey.example>', subject='AW: Interview', at='2027-01-11T14:30', zone='Europe/Berlin'),
    sample('interview_above_old_rejection_inline', 'interview', """
Hi Ada,
We had a change of plans and the role is open again! Could we set up an interview for next week?
Best,
Dana

From: Dana Whitfield <dana@contoso.example>
Sent: Thursday, November 5, 2026 4:12 PM
To: Ada Example
Subject: Your application

Dear Ada, unfortunately we will not be moving forward with your application.
""", sender='Dana Whitfield <dana@contoso.example>', subject='RE: Your application', at=None),
    sample('offer_verbal', 'offer', """
Hi Ada,

I have some very good news. The team has decided to offer you the Senior Applied AI Engineer, Assistants position! The base would be $205,000 with a $20,000 sign-on bonus and you would start on February 1. I'm preparing the paperwork now and we'd love to have your answer by next Wednesday.

Congratulations!
Grace
""", sender='Grace Kim <grace@fabrikam.example>', subject='Fabrikam', due=None),
    sample('offer_revised', 'offer', """
Ada,

I spoke with finance and we were able to increase the base to $225k. The updated offer letter is attached and valid until January 4.

Dana
""", sender='Dana Whitfield <dana@contoso.example>', subject='Re: Offer', due='2027-01-04'),
    sample('offer_nonnative', 'offer', """
Dear Ada,

we are happy to inform you that we want to work with you! Attached you find the contract. The salary is 95.000 EUR per year. Please send it back signed until 8 January.

Kind regards,
Jonas Weber
""", sender='Jonas Weber <jonas@trey.example>', subject='Your contract', due='2027-01-08'),
    sample('reply_checking_salary', 'reply', """
Hi Ada,

Good speaking with you earlier. I checked with the team and the range for this level is $190k to $220k. Does that work for you?

Rahul
""", sender='Rahul Verma <rahul@brightpath.example>', subject='Re: Founding AI Engineer'),
    sample('reply_wants_resume', 'reply', """
Thanks for the quick response, Ada! Can you send me your latest resume and a couple of references? I'll submit you to the client today.

Vikram
""", sender='Vikram Shah <vikram@corelight.example>', subject='Re: Senior LLM Engineer - Remote'),
    sample('reply_delay', 'reply', """
Hi Ada, apologies for the slow reply, I was on leave. The hiring manager is back on Monday and I'll have feedback for you by then.

Tom
""", sender='Tom Becker <tom@alpine.example>', subject='Re: Checking in'),
    sample('reply_linkedin', 'reply', "Sounds good Ada, thanks! What's the best number to reach you on, and are you free tomorrow afternoon?"),
    sample('pitch_founder', 'pitch', """
Ada - saw your talk on evaluation sets and loved it. I'm the CTO of Quillpoint, we're six people building agent infrastructure and need a founding engineer. 180-220k + real equity. Coffee?

Jo Park
""", sender='Jo Park <jo@quillpoint.example>', subject='founding engineer?'),
    sample('pitch_interview_now', 'pitch', """
Dear Professional,

We have an immediate requirement for Python Developer, 12 months contract, Austin TX. Interview: 2 rounds of video. Client is interviewing this week and will make an offer quickly.

Send your updated CV, visa status and availability.

Thanks & Regards,
Rohan Mehta
Vertex Infotech Solutions
""", sender='Rohan Mehta <rohan@vertex.example>', subject='Urgent Requirement || Python Developer || Austin, TX'),
    sample('pitch_follow_up', 'pitch', """
Hi Ada, following up on my note from last week. We're still looking for a Senior Machine Learning Engineer, Pricing at Humongous Insurance and I think your background is a match. Is it worth a short call?

Lena Ortiz
""", sender='Lena Ortiz <lena@humongous.example>', subject='Following up: Senior Machine Learning Engineer'),
    sample('pitch_nonnative', 'pitch', """
Hello Ada, I hope you are well. I search for my client in Munich a Senior Data Engineer (m/f/d) in permanent position, until 100.000 EUR. Are you interested? Then I send you gladly the job description.

Sabine Vogel
Personalberatung Vogel
"""),
    sample('other_survey', 'other', """
Hi Ada,

You recently interviewed with Woodgrove Bank. We'd love your feedback: please take two minutes to complete this short survey about your candidate experience.

Start the survey
""", sender='Woodgrove Bank <no-reply@survey.example>', subject='How was your interview experience?'),
    sample('other_incomplete', 'other', """
Hi Ada,

You started an application for Software Engineer, Search Infrastructure but haven't finished it. Complete your application before the posting closes.

Tailspin Toys Careers
""", sender='Tailspin Toys <tailspin@myworkday.example>', subject='Finish your application'),
    sample('other_receipt', 'other', """
Thanks for your order! Your package will arrive on Friday. Track it here: https://shop.example/track/1
""", sender='Shop <orders@shop.example>', subject='Order confirmed'),
    sample('unsure_forward_alone', 'unsure', """
Hi Ada, we've decided to move forward with you. More soon!

Priya
""", sender='Priya Raman <priya@trey.example>', subject='Re: Trey Research'),
]


third = [
    sample('t_rejection_timing', 'rejection', """
Hi Ada,

Thanks for your time on Thursday. Marcus and I talked it over and we don't think the timing is right, as we need someone who has already run a forecasting platform at this scale. I'm sorry I don't have better news.

Elena
""", sender='Elena Brooks <elena@litware.example>', subject='Re: Litware onsite'),
    sample('t_rejection_lever', 'rejection', """
Ada,

Thank you for giving us the opportunity to learn about your skills and accomplishments. We have carefully reviewed your application for Senior ML Platform Engineer and will not be moving ahead at this time. We hope you will consider applying for future roles.

Proseware
""", sender='Proseware <no-reply@hire.lever.example>', subject='Your application to Proseware'),
    sample('t_rejection_workday_requisition', 'rejection', """
Dear Ada Example,

Requisition R-22018, Software Engineer, Search Infrastructure

After reviewing all applicants, the hiring team has selected a candidate whose qualifications more closely meet the requirements. Your profile will remain active in our system.

Tailspin Toys
""", sender='tailspin@myworkday.example', subject='Your application status'),
    sample('t_rejection_agency', 'rejection', """
Hi Ada, heard back from the client. They liked you but they're going ahead with an internal candidate. I'll keep looking for you.

Rahul
""", sender='Rahul Verma <rahul@brightpath.example>', subject='RE: Founding AI Engineer'),
    sample('t_rejection_sponsorship', 'rejection', """
Hello Ada, thank you for applying. Unfortunately this position does not offer visa sponsorship, so we cannot proceed with your application.

Adatum Talent
""", sender='no-reply@ashby.example', subject='Adatum application'),
    sample('t_confirmation_ashby', 'confirmation', """
Hi Ada,

Thanks for your interest in Litware! This is a confirmation that we've got your application for Staff Machine Learning Engineer, Forecasting. We read each one and aim to reply within ten days. Unfortunately, because of the number of applicants, we can only contact people we'd like to interview.
""", sender='Litware Hiring Team <no-reply@ashby.example>', subject='Thanks for applying to Litware!'),
    sample('t_confirmation_referral', 'confirmation', """
Dear Ada, you were referred by an employee and your application is now under review for Senior Software Engineer, Retrieval. No action is needed from you.
""", sender='Coho Winery <no-reply@greenhouse.example>', subject='Coho Winery application'),
    sample('t_interview_loop', 'interview', """
Hi Ada,

Your interview loop is all set for Tuesday, January 12:
10:00 - 10:45 AM ET Coding with Priya Raman
11:00 - 11:45 AM ET System design with Marcus Bell

See you then!
Grace
""", sender='Grace Kim <grace@fabrikam.example>', subject='Fabrikam onsite schedule', at=None),
    sample('t_interview_call_booked', 'interview', """
You're booked with Kim Novak, Adatum.

Intro call
Thursday, December 17, 2026
4:00pm - 4:30pm (Eastern Time)
""", sender='Scheduling <notifications@calendly.example>', subject='Confirmed: Intro call with Kim Novak', at='2026-12-17T16:00', zone='America/New_York'),
    sample('t_interview_works', 'interview', """
Hey Ada, 11am PT on Friday works on our end for the system design round. Sending an invite now.

Owen
""", sender='Owen Clarke <owen@trey.example>', subject='Re: scheduling', at='2026-12-18T11:00', zone='America/Los_Angeles'),
    sample('t_interview_running_late', 'interview', """
Hi Ada, Marcus has a conflict. Any chance we could switch the interview to 4pm tomorrow, same link?

Elena
""", sender='Elena Brooks <elena@woodgrove.example>', subject='Re: Interview confirmation', at='2026-12-17T16:00', zone=''),
    sample('t_interview_nonnative', 'interview', """
Dear Ada, thank you for your application. We found your profile very interesting and we want to invite you for a talk in our office on 14.01.2027 at 10:00. Please confirm if the date is ok.

Sabine Vogel
Lucerne Publishing
""", sender='Sabine Vogel <s.vogel@lucerne.example>', subject='Invitation'),
    sample('t_assessment_portal', 'assessment', """
Hello Ada, Contoso is moving you to the skills assessment stage. Log in to the portal to begin. The assessment closes on January 3 at 11:59 PM.
""", sender='Contoso <no-reply@testgorilla.example>', subject='Action required', due='2027-01-03'),
    sample('t_assessment_pairing', 'assessment', """
Hi Ada! Before we schedule your onsite, we ask everyone to finish a short coding exercise. Here's the repo. No rush, but ideally have it back to us by Monday.

Jo
""", sender='Jo Park <jo@quillpoint.example>', subject='Next step', due='2026-12-21'),
    sample('t_offer_plain', 'offer', """
Hi Ada, great news. We'd like you to join us as a Senior Data Engineer. Compensation: $185,000 base, 15% bonus. Let us know by Tuesday, December 22 whether you accept.

Lena
""", sender='Lena Ortiz <lena@lucerne.example>', subject='Lucerne Publishing', due='2026-12-22'),
    sample('t_offer_docusign', 'offer', """
Dana Whitfield sent you a document to review and sign.

Contoso Offer Letter - Ada Example.pdf
""", sender='eSignature <notifications@esign.example>', subject='Please sign: Contoso Offer Letter'),
    sample('t_reply_thanks', 'reply', """
Thanks Ada, received. I'll share it with Marcus and come back to you.

Elena
""", sender='Elena Brooks <elena@litware.example>', subject='Re: References'),
    sample('t_reply_question', 'reply', """
Hi Ada, one more thing: are you able to relocate to Seattle, or would you need to stay remote?

Kim
""", sender='Kim Novak <kim@adatum.example>', subject='Re: Adatum'),
    sample('t_pitch_no_company', 'pitch', """
Hi Ada, would you consider a move? A well-funded AI company I'm working with needs a Staff Engineer to lead retrieval. Up to $300k. Happy to share details over the phone.

Lena Ortiz, Summit Talent Partners
"""),
    sample('t_pitch_referral_event', 'pitch', """
Hi Ada, we're hosting a small dinner for search engineers on January 14 and we also have a few open roles at Trey Research, including Senior Software Engineer, Search. Keen to join?

Priya
""", sender='Priya Raman <priya@trey.example>', subject='Dinner and open roles'),
    sample('t_other_social', 'other', "Congrats on five years of building things! Hope all is well with you and the family.", sender='Ana Ruiz <ana@mail.example>'),
    sample('t_other_marketing', 'other', """
Ace your next interview! Our new course covers system design, behavioral questions and negotiating your offer. 40% off until Friday.

Unsubscribe
""", sender='Career Course <hello@course.example>', subject='Get the offer you deserve'),
    sample('t_unsure_pause', 'unsure', """
Hi Ada, hiring for this team is paused until the new year, so your interview won't be scheduled just yet. I'll let you know.

Noor
""", sender='Noor Haddad <noor@proseware.example>', subject='Re: next steps'),
    sample('t_quoted_rejection_only_below', 'reply', """
Hi Ada, thanks for your note, happy to give feedback. The panel wanted to see more depth on evaluation.

Tom

On Mon, Dec 14, 2026 at 3:02 PM Ada Example <ada@example.com> wrote:
> Thanks for letting me know. Could you share any feedback?
>
> On Mon, Dec 14, 2026 at 1:10 PM Tom Becker <tom@alpine.example> wrote:
>> We've decided to move forward with other candidates.
""", sender='Tom Becker <tom@alpine.example>', subject='Re: Your application'),
]


fourth = [
    sample('f_rejection_icims', 'rejection', """
Dear Ada,

We appreciate your interest in the Senior Software Engineer, Search Relevance opportunity with Contoso. At this time, we have elected to continue the process with applicants whose background is more aligned with what we are looking for.

Contoso Talent Acquisition
""", sender='Contoso <no-reply@icims.example>', subject='Contoso - Application status'),
    sample('f_rejection_call', 'rejection', """
Hi Ada, thanks again for all the energy you put into the process. After the debrief we concluded that we won't be making an offer. The bar on distributed systems was the deciding point. You're welcome to try again in twelve months.

Priya
""", sender='Priya Raman <priya@trey.example>', subject='Re: Trey Research onsite'),
    sample('f_rejection_generic', 'rejection', """
Thank you for applying to Wingtip Toys. Your application was not successful on this occasion. We receive hundreds of applications and competition is strong.
""", sender='no-reply@smartrecruiters.example', subject='Your application to Wingtip Toys'),
    sample('f_rejection_nonnative', 'rejection', """
Hello Ada, we discussed with the team and finally we will not continue with you. The profile of other person was more near to our need. Thank you for your understanding.

Luc
""", sender='Luc Moreau <luc@alpineski.example>', subject='Re: Interview'),
    sample('f_rejection_dear_applicant', 'rejection', """
Dear applicant, the vacancy Data Engineer has been closed without a hire. All applications for it have been withdrawn automatically.
""", sender='jobs@coho.example', subject='Vacancy closed'),
    sample('f_confirmation_smart', 'confirmation', """
Hi Ada, this is to let you know we have your application for Machine Learning Engineer, Ranking. Hang tight while we take a look!
""", sender='Humongous Insurance <no-reply@workable.example>', subject='Application submitted'),
    sample('f_confirmation_long', 'confirmation', """
Dear Ada Example,

Thank you for your interest in a career at Woodgrove Bank. Your job application for Senior ML Platform Engineer (Job ID 55120) has been submitted. Should your qualifications match the requirements, a recruiter will contact you to schedule an interview. Please note that Woodgrove Bank never asks for payment or makes an offer without an interview.
""", sender='Woodgrove Bank <careers@woodgrove.example>', subject='Woodgrove Bank: application submitted'),
    sample('f_interview_choose', 'interview', """
Hi Ada, congratulations, you've passed the first stage! For round two you'll speak with two engineers for an hour. Which of these suits you: Mon 11 Jan 3pm, Tue 12 Jan 10am (both CET)?

Jonas
""", sender='Jonas Weber <jonas@trey.example>', subject='Round two'),
    sample('f_interview_confirm', 'interview', """
Great, we're confirmed for Monday at 9:00 AM PT. You'll meet Marcus Bell for the hiring manager interview.

Kim
""", sender='Kim Novak <kim@adatum.example>', subject='Re: Interview times'),
    sample('f_interview_postponed', 'interview', """
Hello Ada, due to a company holiday we have to postpone the technical interview planned for December 24. Would January 5 at 10:30 AM CT suit you?

Owen
""", sender='Owen Clarke <owen@coho.example>', subject='Interview'),
    sample('f_interview_visit', 'interview', """
Hi Ada, the partners would like to have you in for a half day of conversations with the team. What dates in January could you travel to New York?

Maya
""", sender='Maya Okafor <maya@fourthcoffee.example>', subject='Re: Fourth Coffee'),
    sample('f_assessment_link', 'assessment', """
Hello Ada, your Codility test is ready. Click the button below to start. You will have 120 minutes once you begin, and the link is valid until 20 December 2026.
""", sender='Litware via Codility <no-reply@codility.example>', subject='Litware - online test'),
    sample('f_assessment_casual', 'assessment', """
Hey Ada, as a next step could you build a tiny ranking service for us and send over the repo by Sunday? Brief attached.

Sam
""", sender='Sam Lin <sam@quillpoint.example>', subject='small exercise'),
    sample('f_offer_short', 'offer', """
Ada, it's official: you got the job! $210k base, start date is up to you. Formal letter tomorrow.

Elena
""", sender='Elena Brooks <elena@litware.example>', subject='!!!'),
    sample('f_offer_extension', 'offer', """
Hi Ada, no problem at all, we can hold the offer open until January 11. Let me know if you have any questions on the equity.

Grace
""", sender='Grace Kim <grace@fabrikam.example>', subject='Re: Your offer'),
    sample('f_reply_visa', 'reply', """
Hi Ada, quick one before I pass your details along: what is your current visa status, and when could you start?

Rahul
""", sender='Rahul Verma <rahul@brightpath.example>', subject='Re: Senior Data Engineer'),
    sample('f_reply_moving_slowly', 'reply', """
Hi Ada, sorry for the silence. We're a bit behind because of the holidays, but you're still very much in the running and I'll write again in the new year.

Lena
""", sender='Lena Ortiz <lena@lucerne.example>', subject='Re: Any news?'),
    sample('f_pitch_sourcer', 'pitch', """
Hello Ada! I lead talent at Proseware. Your open source work on retrieval is exactly what our search group needs. The role is Senior Software Engineer, Retrieval, fully remote, $180k-$215k. Could I tell you more on Thursday?

Noor Haddad
""", sender='Noor Haddad <noor@proseware.example>', subject='Senior Software Engineer, Retrieval'),
    sample('f_pitch_c2c', 'pitch', """
Hi, Role: Senior Java Engineer. Location: Phoenix, AZ (onsite from day 1). Duration: 12 months. Rate: $62/hr on C2C. Interview mode: video. Share resume and best time to call.
""", sender='Vikram Shah <vikram@corelight.example>', subject='Senior Java Engineer - Phoenix'),
    sample('f_other_event', 'other', """
Your ticket for the Search Meetup on January 14 is confirmed. Doors open at 6pm.
""", sender='Tickets <tickets@events.example>', subject='Your ticket'),
]

# written without sight of the rules, as (kind, sender, subject, text); one the rules cannot settle may be unsure, never another kind
unseen = [
    ('rejection','no-reply@us.greenhouse-mail.io','Your application to Brightwave','Hi Alex,\n\nThanks so much for taking the time to apply for the Senior Data Engineer opening at Brightwave. We received a lot of strong applications, and we won\'t be progressing yours at this time.\n\nWe\'ll keep your details on file.\n\nThe Brightwave Talent Team'),
    ('rejection','jobs@kestrel.example','Update on your application','Hello Alex, unfortunately you were not selected for the Backend Engineer position. We appreciate your interest in Kestrel.'),
    ('rejection','maria@orchid.example','Orchid interview','Hi Alex,\n\nThank you for speaking with the team last week. Everyone enjoyed meeting you, but we have decided to go with a candidate whose experience is a closer match for what we need right now. I\'d be glad to stay in touch.\n\nMaria'),
    ('rejection','no-reply@ashbyhq.com','Thanks for your interest in Larkspur','Hi Alex, After reviewing your background against the needs of the role, we don\'t feel there is a match at the moment. Best of luck.'),
    ('rejection','careers@vantage.example','Vantage: Position update','Dear Candidate,\nThe requisition you applied to, Staff Engineer (R-1042), has been closed and is no longer being filled. Thank you for your interest.'),
    ('rejection','noreply@myworkday.com','Your job application','Thank you for your interest in Harbor Bank. We regret to inform you that you have not been chosen to continue in the selection process for Software Engineer II.'),
    ('interview','dana@fjord.example','Next steps with Fjord','Hi Alex,\n\nGreat news, the team would love to meet you. Could you do a 60 minute video call with our lead engineer on Thursday Jan 7 at 11am PT?\n\nDana'),
    ('interview','no-reply@calendly.com','New event: Technical screen','A new event has been scheduled.\n\nEvent: Technical screen with Quill\nWhen: 2:30pm - 3:15pm Monday, January 4, 2027 (Eastern Time)\nInvitee: Alex Example'),
    ('interview','sam@tidal.example','Onsite','Alex, we\'re excited to bring you onsite! We have Jan 12 or Jan 14 open. Which works? It would be four sessions, about 4 hours.'),
    ('interview','rec@nimbus.example','Reschedule','Hi Alex, so sorry, Priya is out sick tomorrow. Can we move your interview to Friday at 3pm ET instead?'),
    ('interview','talent@copper.example','Schedule your phone screen','Hi Alex,\nThanks for applying to Copper. We\'d like to set up a 30-min phone screen. Please pick a slot here: https://calendly.example/copper'),
    ('offer','lee@juniper.example','Welcome to Juniper!','Hi Alex,\n\nOn behalf of everyone here, I\'m thrilled to extend an offer for the Platform Engineer role. The package is $195,000 base, 10% bonus and 4,000 RSUs. We\'d love your decision by Friday, January 8.\n\nLee'),
    ('offer','hr@mosaic.example','Offer letter attached','Dear Alex, please find attached your offer letter for the position of ML Engineer. Kindly sign and return by 01/05/2027.'),
    ('offer','ben@sable.example','good news','Hey Alex, the team said yes! We want you to join us. I\'ll send the formal letter tonight, but the numbers are 180 base plus equity.'),
    ('assessment','no-reply@hackerrank.com','Invitation: Coding test for Lumen','You have been invited to take the Lumen Backend Coding Test. Duration: 90 minutes. The test link expires on Dec 30, 2026 at 11:59 PM PST.'),
    ('assessment','kai@pebble.example','Take-home','Hi Alex, as a next step we\'d like you to complete a short take-home exercise. It should take about three hours. Please send it back within 5 days.'),
    ('assessment','no-reply@codesignal.com','Complete your assessment','Hi Alex, Granite has requested that you complete the General Coding Assessment. Please finish before January 3.'),
    ('confirmation','no-reply@hire.lever.co','Thank you for applying to Solstice','Hi Alex,\n\nThanks for applying to Solstice! We\'ve received your application for Senior Software Engineer and our team is reviewing it. If there is a fit, someone will reach out.'),
    ('confirmation','noreply@icims.com','Application received','This is an automated message confirming that we have received your resume for requisition 20391, Data Scientist.'),
    ('confirmation','jobs-noreply@linkedin.com','Your application was sent to Marlin','Your application was sent to Marlin\n\nSenior Backend Engineer\nMarlin · Remote\nApplied on December 22, 2026'),
    ('reply','ana@beacon.example','Re: Backend role','Hi Alex, thanks for getting back to me. What are your salary expectations, and when could you start?'),
    ('reply','tom@ridge.example','Re: Intro','Perfect, thanks! I\'ve shared your resume with the hiring manager and will get back to you early next week.'),
    ('reply','joy@cinder.example','Re: Staff Engineer','Could you send me a few times that work for a quick chat next week?'),
    ('reply','ivy@delta.example','Quick question','Hi Alex, one thing the team asked: are you open to working from our Denver office two days a week?'),
    ('pitch','kim@talentbridge.example','Exciting opportunity','Hi Alex, I came across your profile and was impressed by your work on search systems. I\'m recruiting for a Staff Engineer at a Series B fintech, fully remote, $220-260k. Would you be open to a chat?'),
    ('pitch','raj@staffpro.example','Java Developer - 6 months contract','Hi, Hope you are doing well. We have an urgent requirement for a Java Developer, location Plano TX, W2 only. Please share your updated resume and rate.'),
    ('pitch','lena@acorn.example','Acorn is hiring','Hey Alex! I lead engineering at Acorn. We\'re building tools for warehouse teams and looking for our second backend hire. Your background looks like a great fit. Interested in learning more?'),
    ('other','no-reply@linkedin.com','30 new jobs for you','New jobs that match your preferences\nSenior Engineer at Foo\nPlatform Engineer at Bar\nSee all jobs'),
    ('other','newsletter@levels.example','Weekly tech pay digest','This week: how offers changed in Q4, five interview questions to know, and why companies are rejecting fewer candidates.'),
    ('other','billing@gym.example','Your membership','Unfortunately your payment did not go through. Please update your card to keep your membership active.'),
    ('other','mom@family.example','Dinner','Are we still on for Sunday at 6? Let me know if you want me to bring dessert.'),
    ('confirmation','talent@opal.example','We got it','Hey Alex, just a note to say your application for Infrastructure Engineer landed safely. We read every one, so give us a week or two.'),
    ('rejection','no-reply@smartrecruiters.com','Regarding your application at Topaz','Dear Alex, while your qualifications are impressive, we are pursuing other applicants whose skills more closely align with the Site Reliability Engineer role.'),
    ('interview','eve@slate.example','Moving forward','Hi Alex, we\'ve decided to move forward with you to the final round! It will be a panel with three engineers. I\'ll follow up with a calendar invite.'),
    ('reply','gus@flint.example','Re: Interview','Unfortunately I\'m travelling that day. Would the week after work for you?'),
    ('rejection','pat@coral.example','Re: Platform Engineer','Hi Alex, quick update: the role has been put on hold because of budget changes, so we have to stop the process here. Sorry about that.'),
    ('offer','nia@amber.example','Verbal','Hi Alex, congratulations! We\'d like to offer you the Senior ML Engineer role. Can we talk at 4pm today to go through the details?'),
    ('interview','ops@birch.example','Interview confirmation','This confirms your interview with Birch on Wednesday, January 6 at 10:00 AM CST with Omar Reyes. Join: https://meet.example/abc'),
    ('pitch','zoe@search.example','Principal Engineer | $300k','Alex, are you the right person to talk to about new roles? My client pays up to $300k. Happy to share the job description.'),
    ('confirmation','no-reply@jobvite.com','Thanks!','We appreciate your interest in joining Willow. Your submission for QA Lead is complete. You will only be contacted if selected for an interview.'),
]

# one role refused and another offered
mixed = ("Hi Alex, we won't be moving forward with your application for the Data Engineer role. We do have an opening on our Search team "
         "that looks like a better fit. Would you be interested in talking about it?")
