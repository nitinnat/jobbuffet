-------------------------------- MODULE FirstScan --------------------------------
(* The first scan (discover.first_scan), which saves what it has so far while setup may still change the profile, and the
   scheduler that starts it again (discover.start_scheduler, server.start_scan after a setup save).
   A board stands for its rows: none yet, live or stale, the profile that sifted them and when they were first seen. Every
   board has a posting each profile keeps, so its rows must never disappear. Hourly scans of a finished feed, which save once at
   the end, are left out, and so are decisions and leads: the scan writes only the feed, in one transaction (discover.save).
   A board read whole is sifted again from memory; a narrowed one is asked again. Both are the same step here, and either may
   be refused, which is more than the code allows for the first.
   Recheck = FALSE saves without comparing the profile again under store.lock. *)
EXTENDS Naturals

CONSTANTS Boards, MaxSaves, MaxCrashes, MaxRefusals, Recheck

None == 99                 \* no profile: a board not read, or a feed without `draft`
Rows == [state |-> "none", used |-> None, at |-> 0]
Unread == [used |-> None, ok |-> FALSE, at |-> 0]

VARIABLES
    profile,    \* discover.keeps() of the profile as saved
    setup,      \* setup.needed(): the wizard is open
    feed,       \* the stored feed
    clock,
    running,    \* server.scan_lock
    prev,       \* the feed as it was when the scan started
    found,      \* what each board answered in this scan
    asking,     \* the profile each board being read is read under
    pc, report, key,
    crashes, refusals

vars == <<profile, setup, feed, clock, running, prev, found, asking, pc, report, key, crashes, refusals>>
scan == <<running, prev, found, asking, pc, report, key>>

Empty == [rows |-> [b \in Boards |-> Rows], checked |-> FALSE, first |-> 0, draft |-> None]
Outdated(f) == f.draft # None /\ f.draft # profile

Init ==
    /\ profile = 0 /\ setup = TRUE /\ feed = Empty /\ clock = 1
    /\ running = FALSE /\ prev = Empty /\ found = [b \in Boards |-> Unread] /\ asking = [b \in Boards |-> None]
    /\ pc = "read" /\ report = Empty /\ key = 0 /\ crashes = 0 /\ refusals = 0

\* setup.save, under store.lock
SaveProfile ==
    /\ setup /\ profile < MaxSaves /\ profile' = profile + 1
    /\ UNCHANGED <<setup, feed, clock, scan, crashes, refusals>>
\* setup.finish; the wizard can also be left open for good
Finish ==
    /\ setup /\ setup' = FALSE
    /\ UNCHANGED <<profile, feed, clock, scan, crashes, refusals>>

Start ==
    /\ ~running /\ (~feed.checked \/ Outdated(feed))
    /\ running' = TRUE /\ prev' = feed /\ found' = [b \in Boards |-> Unread] /\ asking' = [b \in Boards |-> None]
    /\ pc' = "read"
    /\ UNCHANGED <<profile, setup, feed, clock, report, key, crashes, refusals>>

\* read(n): the profile is noted before the board is asked
Ask(b) ==
    /\ running /\ asking[b] = None /\ found[b].used # profile
    /\ asking' = [asking EXCEPT ![b] = profile]
    /\ UNCHANGED <<profile, setup, feed, clock, running, prev, found, pc, report, key, crashes, refusals>>
\* a board that answered before and is now refused keeps its first answer, its rows sifted again
Answer(b) ==
    /\ running /\ pc = "read" /\ asking[b] # None
    /\ \/ found' = [found EXCEPT ![b] = [used |-> asking[b], ok |-> TRUE, at |-> clock]] /\ UNCHANGED refusals
       \/ /\ refusals < MaxRefusals /\ refusals' = refusals + 1
          /\ found' = [found EXCEPT ![b] = [used |-> asking[b], ok |-> @.ok, at |-> IF @.ok THEN @.at ELSE clock]]
    /\ asking' = [asking EXCEPT ![b] = None] /\ clock' = clock + 1
    /\ UNCHANGED <<profile, setup, feed, running, prev, pc, report, key, crashes>>

Final == \A b \in Boards : asking[b] = None /\ found[b].used = profile

Row(b) ==
    LET old == prev.rows[b] IN
    IF found[b].used = None THEN IF old.state = "none" THEN old ELSE [old EXCEPT !.used = profile]
    ELSE IF found[b].ok THEN [state |-> "live", used |-> profile, at |-> IF old.state = "none" THEN found[b].at ELSE old.at]
    ELSE IF old.state = "none" THEN old ELSE [old EXCEPT !.state = "stale"]

\* compiled(), outside the lock
Compile ==
    /\ running /\ pc = "read" /\ key' = profile /\ pc' = "save" /\ clock' = clock + 1
    /\ Final \/ \E b \in Boards : found[b].used # None \/ prev.rows[b].state # "none"
    /\ report' = [rows |-> [b \in Boards |-> Row(b)], checked |-> Final, first |-> clock, draft |-> profile]
    /\ report' # [feed EXCEPT !.first = clock]
    /\ UNCHANGED <<profile, setup, feed, running, prev, found, asking, crashes, refusals>>
\* with store.lock: keeps(), setup.needed() and save() are one step
Save ==
    /\ running /\ pc = "save" /\ pc' = "read"
    /\ IF Recheck /\ profile # key
         THEN UNCHANGED <<feed, running>>
         ELSE /\ feed' = [report EXCEPT !.draft = IF report.checked /\ ~setup THEN None ELSE @]
              /\ running' = ~report.checked
    /\ UNCHANGED <<profile, setup, clock, prev, found, asking, report, key, crashes, refusals>>

\* the app is closed: only the database is left
Crash ==
    /\ running /\ crashes < MaxCrashes /\ crashes' = crashes + 1 /\ running' = FALSE
    /\ UNCHANGED <<profile, setup, feed, clock, prev, found, asking, pc, report, key, refusals>>

Settled == ~running /\ feed.checked /\ ~Outdated(feed)
Done == Settled /\ UNCHANGED vars

Next == SaveProfile \/ Finish \/ Start \/ Compile \/ Save \/ Crash \/ Done \/ \E b \in Boards : Ask(b) \/ Answer(b)

Fairness == WF_vars(Start) /\ WF_vars(Save) /\ SF_vars(Compile /\ Final) /\ \A b \in Boards : WF_vars(Ask(b)) /\ SF_vars(Answer(b))
Spec == Init /\ [][Next]_vars /\ Fairness

-----------------------------------------------------------------------------
\* a feed that will not be read again before the hour holds only what the saved profile keeps
RightProfile == feed.checked /\ ~Outdated(feed) => \A b \in Boards : feed.rows[b].state = "live" => feed.rows[b].used = profile
\* none of the first scan's roles counts as new
NoneNew == \A b \in Boards : feed.rows[b].state # "none" => feed.rows[b].at <= feed.first
\* only a board that refused has stale rows
StaleOnlyIfRefused == (\E b \in Boards : feed.rows[b].state = "stale") => refusals > 0
\* no save takes a board's rows away
RowsKept == [][\A b \in Boards : feed.rows[b].state # "none" => feed'.rows[b].state # "none"]_vars
\* a scan closed halfway or overtaken by setup is finished in the end
Finishes == <>[]Settled
=============================================================================
