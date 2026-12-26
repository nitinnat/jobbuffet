--------------------------------- MODULE Pipeline ---------------------------------
(* One lead through the pipeline (pipeline.py): its stage, derived by replaying its event history, the follow-up
   reminders, "I applied" and its undo, the actions of Your move and theirs, and deleting a wrong entry. Line numbers are those of this branch; Fixed = FALSE models main before it
   (3328cd5): replay's `applied` always moving the stage to Applied, and record() dropping followUp on every `saved`
   or `applied` event.
   Abstractions: every event is dated the same day, so replay's day order is the recorded order, every application
   has the same date (followUp always names the current one) and a `saved` always withdraws what came before it. A
   `note` changes nothing replay reads and `closed` and `ghosted` replay as `rejected`, so none is drawn as an event; `closed`
   is still recorded by a stage change to Closed. Versions (409 on a stale one) are left out, and so is the file
   uploaded to an application form (lead['uploaded']), which no event names. *)
EXTENDS Naturals, Sequences

CONSTANTS Requests, MaxEvents, Fixed,
    Edits       \* whether Your move's undo and deleted entries are drawn; Pipeline.edits.cfg checks them, without `snap` and over
                \* one request, to stay small

None == "none"
Stages == {"Saved", "Recruiter", "Applied", "Interview", "Offer", "Closed"}
Kinds == {"saved", "applied", "recruiter_reply", "inbound", "interview", "offer", "rejected", "follow_up_sent"}
Clearing == {"interview", "offer", "rejected", "closed", "ghosted"}       \* pipeline.clearing after the recruiter_reply branch
StageOf(k) == CASE k = "saved" -> "Saved" [] k = "applied" -> "Applied" [] k \in {"recruiter_reply", "inbound"} -> "Recruiter"
                [] k = "interview" -> "Interview" [] k = "offer" -> "Offer" [] OTHER -> "Closed"
EventOf(s) == CASE s = "Saved" -> "saved" [] s = "Applied" -> "applied" [] s = "Recruiter" -> "recruiter_reply"
                [] s = "Interview" -> "interview" [] s = "Offer" -> "offer" [] OTHER -> "closed"
Blank == [stage |-> "Saved", apps |-> 0, open |-> FALSE, sent |-> 0, answered |-> FALSE]
NoFollowUp == [dismissed |-> 0, snoozed |-> 0]
NoReminder == [n |-> 0, snoozed |-> FALSE]

\* replay, one event (pipeline.py:187-205)
Step(st, e) ==
    LET k == e.kind
        next ==
          CASE k = "saved" -> Blank                                                                        \* 187-189
            [] k = "applied" ->                                                                            \* 190-195
                 IF st.open /\ st.stage # "Closed" THEN st
                 ELSE IF ~Fixed \/ st.stage \in {"Saved", "Recruiter", "Closed"}
                        THEN [st EXCEPT !.stage = "Applied", !.open = TRUE, !.sent = 0, !.answered = FALSE,
                                        !.apps = @ + 1]
                        ELSE [st EXCEPT !.open = TRUE, !.sent = 0, !.apps = @ + 1]
            [] k = "follow_up_sent" -> IF st.open THEN [st EXCEPT !.sent = @ + 1] ELSE st                   \* 198-200
            [] k \in {"recruiter_reply", "inbound"} ->                                                    \* 201-202
                 [st EXCEPT !.answered = TRUE, !.stage = IF st.stage = "Saved" THEN "Recruiter" ELSE st.stage]
            [] k \in Clearing /\ ~(k = "interview" /\ st.stage = "Offer") ->                                \* 203-204
                 [st EXCEPT !.answered = TRUE, !.stage = StageOf(k)]
            [] OTHER -> st
    IN IF e.stage = None THEN next ELSE [next EXCEPT !.stage = e.stage]                                    \* 205

RECURSIVE Fold(_, _)
Fold(st, es) == IF es = <<>> THEN st ELSE Fold(Step(st, Head(es)), Tail(es))
Replay(es) == Fold(Blank, es)

\* pipeline.reminder (255-271): the next follow-up of an open, unanswered application, after those sent or dismissed
Reminder(es, fu) ==
    LET st == Replay(es)
        handled == st.sent + fu.dismissed IN
      IF ~st.open \/ st.apps = 0 \/ st.answered \/ handled >= 2 THEN NoReminder
      ELSE [n |-> handled + 1, snoozed |-> fu.snoozed = handled + 1]

VARIABLES
    exists,     \* the lead is stored
    events,     \* its history
    followUp,   \* lead['followUp']: dismissed reminders and the one snoozed
    sent,       \* requests whose résumé copy is kept in lead['sent']
    stage,      \* lead['stage'] as stored
    last,       \* the last action, for the properties
    snap,       \* what the lead showed before the last "I applied"
    was         \* lead['last']['was']: the followUp a Your move action found, which its undo puts back; the next write drops it. Here
                \* with what the lead showed then

vars == <<exists, events, followUp, sent, stage, last, snap, was>>

Obs == [exists |-> exists, events |-> events, sent |-> sent, stage |-> stage, reminder |-> Reminder(events, followUp)]
Gone == exists' = FALSE /\ events' = <<>> /\ followUp' = NoFollowUp /\ sent' = {} /\ stage' = "Saved"

NoWas == [followUp |-> NoFollowUp, obs |-> None]

Init ==
    /\ exists = FALSE /\ events = <<>> /\ followUp = NoFollowUp /\ sent = {} /\ stage = "Saved"
    /\ last = [act |-> "none", kind |-> None, req |-> None, fresh |-> FALSE]
    /\ snap = Obs
    /\ was = NoWas

Event(k, s, r) == [kind |-> k, stage |-> s, req |-> r]

\* pipeline.record (218-226) then derive (209-215)
Record(es, k, s, r) ==
    LET after == Append(es, Event(k, s, r))
        drop == IF Fixed THEN Replay(after).apps # Replay(es).apps ELSE k \in {"saved", "applied"} IN
      /\ events' = after
      /\ followUp' = IF drop THEN NoFollowUp ELSE followUp
      /\ stage' = Replay(after).stage

Did(act, k, r) == last' = [act |-> act, kind |-> k, req |-> r, fresh |-> FALSE]

\* POST /leads for a new lead: server.py:493-499 into pipeline.edited (229-247), a `saved` event and the stage asked for;
\* POST /leads/<id>/form for a new lead (pipeline.form) is this with Saved, and changes nothing here for a stored one
Create(s) ==
    /\ ~exists
    /\ exists' = TRUE /\ sent' = {} /\ followUp' = NoFollowUp
    /\ LET es == IF s = "Saved" THEN <<Event("saved", None, None)>>
                 ELSE <<Event("saved", None, None), Event(EventOf(s), s, None)>> IN
         events' = es /\ stage' = Replay(es).stage
    /\ Did("create", s, None) /\ UNCHANGED snap /\ was' = NoWas

\* POST /leads/<id>/event: pipeline.post (467-523), record at 505
AddEvent(k) ==
    /\ exists /\ Len(events) < MaxEvents
    /\ Record(events, k, None, None)
    /\ Did("event", k, None) /\ UNCHANGED <<exists, sent, snap>> /\ was' = NoWas

\* POST /leads with a new stage: pipeline.edited, 245-246
SetStage(s) ==
    /\ exists /\ Len(events) < MaxEvents /\ s # Replay(events).stage
    /\ Record(events, EventOf(s), s, None)
    /\ Did("stage", s, None) /\ UNCHANGED <<exists, sent, snap>> /\ was' = NoWas

\* POST /leads/<id>/apply: pipeline.post 483-484 (a retried request changes nothing) and pipeline.apply (430-447),
\* which creates the lead with a `saved` event when needed and keeps the résumé sent when one is named:
\* its PDF and record, and its name on the `applied` event, which Undo withdraws with the event
Apply(r) ==
    /\ Len(events) + 2 <= MaxEvents
    /\ IF exists /\ \E i \in 1..Len(events) : events[i].req = r
         THEN Did("retry", "applied", r) /\ UNCHANGED <<exists, events, followUp, sent, stage, snap>> /\ was' = NoWas
         ELSE /\ snap' = (IF Edits THEN snap ELSE Obs) /\ was' = NoWas
              /\ last' = [act |-> "apply", kind |-> "applied", req |-> r, fresh |-> TRUE]
              /\ exists' = TRUE
              /\ \E keep \in BOOLEAN : sent' = (IF exists THEN sent ELSE {}) \cup (IF keep THEN {r} ELSE {})
              /\ IF exists
                   THEN Record(events, "applied", None, r)
                   ELSE LET es == <<Event("saved", None, r), Event("applied", None, r)>> IN
                          events' = es /\ followUp' = NoFollowUp /\ stage' = Replay(es).stage

\* POST /triage/act: triage.act records what a message says, tagged with its request; a resend changes nothing. Undo also
\* puts back the fields it filled in and the round it added (pipeline.restore), which are left out here as is that round's
\* own event, the one AddRound draws
Message(r, k) ==
    /\ exists /\ Len(events) < MaxEvents
    /\ ~\E i \in 1..Len(events) : events[i].req = r
    /\ snap' = (IF Edits THEN snap ELSE Obs)
    /\ last' = [act |-> "apply", kind |-> k, req |-> r, fresh |-> TRUE]
    /\ Record(events, k, None, r)
    /\ UNCHANGED <<exists, sent>> /\ was' = NoWas

\* POST /leads/<id>/undo: pipeline.undo (450-463) withdraws that request's events and résumé copies, and deletes the
\* lead when the request created it
Undo(r) ==
    /\ exists /\ \E i \in 1..Len(events) : events[i].req = r
    /\ LET mine == SelectSeq(events, LAMBDA e : e.req = r)
           kept == SelectSeq(events, LAMBDA e : e.req # r) IN
         IF Head(mine).kind = "saved"
           THEN Gone
           ELSE /\ events' = kept /\ sent' = sent \ {r} /\ stage' = Replay(kept).stage
                /\ UNCHANGED <<exists, followUp>>
    /\ last' = [act |-> "undo", kind |-> None, req |-> r, fresh |-> last.act = "apply" /\ last.req = r /\ last.fresh]
    /\ UNCHANGED snap /\ was' = NoWas

\* POST /leads/<id>/followup: pipeline.defer. From Your move it carries a request, and pipeline.post keeps what it found
Defer(action) ==
    /\ exists
    /\ was' = IF Edits THEN [followUp |-> followUp, obs |-> Obs] ELSE NoWas
    /\ LET due == Reminder(events, followUp) IN
         /\ due.n > 0
         /\ followUp' = IF action = "dismiss" THEN [dismissed |-> followUp.dismissed + 1, snoozed |-> 0]
                        ELSE [followUp EXCEPT !.snoozed = due.n]
    /\ Did("list", None, None) /\ UNCHANGED <<exists, events, sent, stage, snap>>

\* POST /leads/<id>/event with a request: "Mark followed up" and "Mark ghosted" (which replays as `rejected`) in Your move
ListEvent(k) ==
    /\ exists /\ Len(events) < MaxEvents
    /\ was' = [followUp |-> followUp, obs |-> Obs]
    /\ Record(events, k, None, "list")
    /\ Did("list", k, "list") /\ UNCHANGED <<exists, sent, snap>>

\* its undo, which the version refuses once anything else changed the lead: the event it recorded goes and what it found returns
ListUndo ==
    /\ exists /\ last.act = "list"
    /\ LET kept == IF last.kind = None THEN events ELSE SubSeq(events, 1, Len(events) - 1) IN
         events' = kept /\ stage' = Replay(kept).stage
    /\ followUp' = was.followUp
    /\ Did("listundo", None, None) /\ UNCHANGED <<exists, sent, snap>> /\ was' = NoWas

\* POST /leads/<id>/withdraw: pipeline.withdraw deletes one entry other than the first, with the résumé kept for it. The round
\* an entry scheduled goes too, and is left out here
Withdraw(i) ==
    /\ exists /\ i \in 2..Len(events)
    /\ LET kept == SubSeq(events, 1, i - 1) \o SubSeq(events, i + 1, Len(events)) IN
         events' = kept /\ stage' = Replay(kept).stage
    /\ sent' = IF events[i].kind = "applied" THEN sent \ {events[i].req} ELSE sent
    /\ Did("withdraw", None, None) /\ UNCHANGED <<exists, followUp, snap>> /\ was' = NoWas

\* POST /leads/<id>/interview: pipeline.interview (376-402). Adding a round before Interview records an `interview`
\* event tagged with the round (398-401); deleting the round withdraws it (387-390)
AddRound ==
    /\ exists /\ Len(events) < MaxEvents /\ Replay(events).stage \in {"Saved", "Recruiter", "Applied"}
    /\ ~\E i \in 1..Len(events) : events[i].req = "round"
    /\ Record(events, "interview", None, "round")
    /\ Did("event", "interview", "round") /\ UNCHANGED <<exists, sent, snap>> /\ was' = NoWas
DeleteRound ==
    /\ exists /\ \E i \in 1..Len(events) : events[i].req = "round"
    /\ LET kept == SelectSeq(events, LAMBDA e : e.req # "round") IN events' = kept /\ stage' = Replay(kept).stage
    /\ Did("round", None, None) /\ UNCHANGED <<exists, followUp, sent, snap>> /\ was' = NoWas

\* POST /leads with deleted: server.py:497-502
Delete == exists /\ Gone /\ Did("delete", None, None) /\ UNCHANGED snap /\ was' = NoWas

Next ==
    \/ \E s \in Stages : Create(s) \/ SetStage(s)
    \/ \E k \in Kinds : AddEvent(k)
    \/ \E r \in Requests : Apply(r) \/ Undo(r)
    \/ \E r \in Requests, k \in {"rejected", "offer", "recruiter_reply", "inbound"} : Message(r, k)
    \/ \E action \in {"dismiss", "snooze"} : Defer(action)
    \/ Edits /\ (\/ \E k \in {"follow_up_sent", "rejected"} : ListEvent(k)
                 \/ ListUndo
                 \/ \E i \in 2..MaxEvents : Withdraw(i))
    \/ AddRound \/ DeleteRound \/ Delete

Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
\* the stored stage is always the one the history replays to
StageDerived == exists => stage = Replay(events).stage

\* undoing "I applied" or an action of Your move straight after it leaves the lead as it was: history, résumé copies, stage and
\* reminders. A résumé copy is never kept without the application it was sent with
SentKept == \A r \in sent : \E i \in 1..Len(events) : events[i].kind = "applied" /\ events[i].req = r
UndoExact == last.act = "undo" /\ last.fresh => Obs = snap

\* the funnel: an event moves the lead only as the product defines; `saved`, a closing event, a reapplication after
\* Closed and a stage chosen by hand are the only ways back
Allowed(k, s) ==
    CASE k = "saved" -> {"Saved"}
      [] k \in {"rejected", "closed"} -> {"Closed"}
      [] k = "applied" -> CASE s = "Recruiter" -> {"Applied", "Recruiter"}   \* Recruiter set by hand on an open application
                             [] s \in {"Saved", "Closed"} -> {"Applied"}
                             [] OTHER -> {s}
      [] k \in {"recruiter_reply", "inbound"} -> IF s = "Saved" THEN {"Recruiter"} ELSE {s}
      [] k = "interview" -> IF s = "Offer" THEN {"Offer"} ELSE {"Interview"}
      [] k = "offer" -> {"Offer"}
      [] OTHER -> {s}
LegalStep ==
    /\ exists /\ exists' /\ last'.act \in {"event", "apply"} => stage' \in Allowed(last'.kind, stage)
    /\ exists' /\ last'.act \in {"create", "stage"} => stage' = last'.kind
LegalTransitions == [][LegalStep]_vars
ListUndoExact == [][last'.act = "listundo" => Obs' = was.obs]_vars
=============================================================================
