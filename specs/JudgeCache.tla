------------------------------- MODULE JudgeCache -------------------------------
(* The background fit judge (judge.py), the routes that start it (server.py), the daily call cap it shares with every
   other model call (llm.py) and the scored-feed cache that serves its reads (scored.py).
   Line numbers are those of this branch. Fixed = FALSE models main before 3328cd5: judge.run without the `again`
   loop, judge.start without setting it, and llm.ask checking the cap without reserving a slot. Reuse = FALSE models
   main before the posting/candidate split (2f00abb): a read whose inputs changed stops ranking and every one is read
   again with no daily slice.
   Abstractions: one settings write stands for any POST /settings or material résumé edit; ctx stands for
   judge.candidate (rubric, candidate facts, profile setting, model chain), so a read stored under an older ctx is stale.
   post[j] stands for judge.fingerprint(job), the posting text; a scan may change it.
   The Jev pre-screen (judge.screen) runs before each run's pool: screens[j] is the posting it screened and whether the
   screen skips the generative read (judge.skips) and whether it rates the role good or better (judge.promising). Its
   candidate fingerprint is left out: a changed one only screens again, and a screen counts while its posting is current.
   Jev has its own daily cap, JevCap, apart from Cap. A run whose screen got through the whole feed takes its pool from
   the screen, only the roles rated good or better (judge.screening); one stopped by the cap takes the rule pool. Today's
   roles and the pool's size ceiling only order and trim the pool, so they are left out.
   Every critical section of store.lock is one step: nothing holds store.lock while waiting on another lock. *)
EXTENDS Integers, FiniteSets

CONSTANTS Jobs, Cap, JevCap, Slice, Passes, MaxUpdates, MaxScans, MaxDrafts, MaxReads, Fixed, Reuse, Publish

Slots == {1, 2}            \* judge threads; a second alive at once would be a double start
NoRead == -1
Unread == [ctx |-> -1, post |-> -1]
NoScreen == [post |-> -1, skip |-> FALSE, good |-> FALSE]
Versions == [j : Nat, k : Nat, s : Nat]

VARIABLES
    settings,   \* llm-settings.json
    sver,       \* writes of llm-settings.json
    judgments,  \* the judgments table: the ctx and posting each job was judged under
    post,       \* the current posting text of each job in openings.json
    jver,       \* writes to judgments
    screens,    \* the screens table: the posting each job was screened under and whether the screen skips the read
    kver,       \* writes to screens
    jevSent,    \* history: Jev calls today
    used,       \* the usage table: calls recorded today on the capped provider
    refreshed,  \* the usage table: calls recorded today under the judge-refresh feature
    flying,     \* llm.flying
    sent,       \* history: calls that reached the provider today
    running,    \* judge.running
    again,      \* judge.state['again']
    building,   \* scored.building
    cache,      \* scored.cache: the digests it is keyed by and the versions its snapshot was built from
    jpc, jrows, jcur, jjob, jcalls, jbefore, jpass, jtodo, jsnap, jkind, jskip, jjev,
    spc, updates, cpc, scans, dpc, drafts,
    rpc, reads, rstart, rkey, rsnap

judgeVars == <<jpc, jrows, jcur, jjob, jcalls, jbefore, jpass, jtodo, jsnap, jkind, jskip, jjev>>
Screening == <<screens, kver, jevSent>>
vars == <<settings, sver, judgments, post, jver, Screening, used, refreshed, flying, sent, running, again, building, cache, judgeVars,
          spc, updates, cpc, scans, dpc, drafts, rpc, reads, rstart, rkey, rsnap>>

Exhausted == IF Fixed THEN used + flying >= Cap ELSE used >= Cap    \* llm.exhausted, llm.py:271-274

\* judge.due, judge.py:260-270, for a read r of a posting whose text is p: none, a refresh, or new
Due(r, p) == IF r.post # p THEN "new" ELSE IF r.ctx # settings.ctx THEN "refresh" ELSE "none"
\* judge.apply, judge.py:394-401: a stored read ranks whatever its age; main ranked only a current one
Shown(j) == IF Reuse THEN judgments[j] # Unread ELSE Due(judgments[j], post[j]) = "none"
\* judge.apply, judge.py:402-409, and server.judge_pool, server.py:114: a role with no read whose screen of its current
\* posting skips the read ranks on the screen and is left out of the pool; a read always wins over a screen
Skipped(j) == judgments[j] = Unread /\ screens[j].post = post[j] /\ screens[j].skip
\* judge.promising, judge.py:353-357: a role read or not whose screen of its current posting rates it below good
ScreenedOut(j) == screens[j].post = post[j] /\ ~screens[j].good

Init ==
    /\ settings \in [ctx : {0}, enabled : BOOLEAN]
    /\ sver = 0 /\ jver = 0 /\ kver = 0 /\ jevSent = 0
    /\ screens = [j \in Jobs |-> NoScreen]
    /\ judgments = [j \in Jobs |-> Unread]
    /\ post = [j \in Jobs |-> 0]
    /\ used = 0 /\ refreshed = 0 /\ flying = 0 /\ sent = 0
    \* server.py:562 starts the judge at boot
    /\ running = TRUE
    /\ again = Fixed
    /\ jpc = [s \in Slots |-> IF s = 1 THEN "begin" ELSE "none"]
    /\ jrows = [s \in Slots |-> [j \in Jobs |-> Unread]]
    /\ jcur = [s \in Slots |-> [ctx |-> 0, enabled |-> FALSE]]
    /\ jjob = [s \in Slots |-> CHOOSE j \in Jobs : TRUE]
    /\ jcalls = [s \in Slots |-> 0] /\ jbefore = [s \in Slots |-> 0] /\ jpass = [s \in Slots |-> 0]
    /\ jtodo = [s \in Slots |-> {}]
    /\ jsnap = [s \in Slots |-> [j \in Jobs |-> 0]] /\ jkind = [s \in Slots |-> "new"] /\ jskip = [s \in Slots |-> {}]
    /\ jjev = [s \in Slots |-> FALSE]
    /\ building = "none"
    /\ cache = [claims |-> [j |-> NoRead, k |-> NoRead, s |-> NoRead], snap |-> [j |-> NoRead, k |-> NoRead, s |-> NoRead]]
    /\ spc = "idle" /\ updates = 0 /\ cpc = "idle" /\ scans = 0 /\ dpc = "idle" /\ drafts = 0
    /\ rpc = "idle" /\ reads = 0
    /\ rstart = [j |-> 0, k |-> 0, s |-> 0] /\ rkey = [j |-> 0, k |-> 0, s |-> 0] /\ rsnap = [j |-> 0, k |-> 0, s |-> 0]

-----------------------------------------------------------------------------
(* judge.start, judge.py:501-506: Fixed sets again (502) before trying the lock (503) *)
Acquire ==
    \/ /\ ~running
       /\ running' = TRUE
       /\ \E s \in Slots : jpc[s] = "none" /\ jpc' = [jpc EXCEPT ![s] = "begin"]   \* Thread(...).start(), 505
    \/ /\ running /\ UNCHANGED <<running, jpc>>                                     \* refused, 504

(* POST /settings, server.py:471 llm.update (llm.py:417-455, under store.lock) then 474 judge.start *)
SettingsWrite ==
    /\ spc = "idle" /\ updates < MaxUpdates
    /\ \/ settings' = [settings EXCEPT !.ctx = @ + 1]
       \/ settings' = [settings EXCEPT !.enabled = ~@]
    /\ sver' = sver + 1 /\ updates' = updates + 1
    /\ spc' = IF Fixed THEN "mark" ELSE "acquire"
    /\ UNCHANGED <<judgments, post, jver, Screening, used, refreshed, flying, sent, running, again, building, cache, judgeVars, cpc,
                   scans, dpc, drafts, rpc, reads, rstart, rkey, rsnap>>
SettingsMark ==
    /\ spc = "mark" /\ again' = TRUE /\ spc' = "acquire"
    /\ UNCHANGED <<settings, sver, judgments, post, jver, Screening, used, refreshed, flying, sent, running, building, cache, judgeVars,
                   updates, cpc, scans, dpc, drafts, rpc, reads, rstart, rkey, rsnap>>
SettingsStart ==
    /\ spc = "acquire" /\ Acquire /\ spc' = "idle"
    /\ UNCHANGED <<settings, sver, judgments, post, jver, Screening, used, refreshed, flying, sent, again, building, cache, jrows, jcur,
                   jjob, jcalls, jbefore, jpass, jtodo, jsnap, jkind, jskip, jjev, updates, cpc, scans, dpc, drafts, rpc, reads, rstart, rkey,
                   rsnap>>
Settings == SettingsWrite \/ SettingsMark \/ SettingsStart

(* server.run_scan, server.py:94-100: the scan, which may change a posting, then judge.start. The first scan also saves what it
   has while it runs (discover.first_scan), without starting the judge: Publish = TRUE, in a small config of its own *)
ScanPublish ==
    /\ Publish /\ cpc = "idle" /\ scans < MaxScans /\ cpc' = "publishing"
    /\ \E j \in Jobs : post' = [post EXCEPT ![j] = @ + 1]
    /\ UNCHANGED <<settings, sver, judgments, jver, Screening, used, refreshed, flying, sent, running, again, building, cache,
                   judgeVars, spc, updates, scans, dpc, drafts, rpc, reads, rstart, rkey, rsnap>>
ScanDone ==
    /\ cpc \in {"idle", "publishing"} /\ scans < MaxScans /\ scans' = scans + 1
    /\ \/ UNCHANGED post
       \/ \E j \in Jobs : post' = [post EXCEPT ![j] = @ + 1]
    /\ cpc' = IF Fixed THEN "mark" ELSE "acquire"
    /\ UNCHANGED <<settings, sver, judgments, jver, Screening, used, refreshed, flying, sent, running, again, building, cache,
                   judgeVars, spc, updates, dpc, drafts, rpc, reads, rstart, rkey, rsnap>>
ScanMark ==
    /\ cpc = "mark" /\ again' = TRUE /\ cpc' = "acquire"
    /\ UNCHANGED <<settings, sver, judgments, post, jver, Screening, used, refreshed, flying, sent, running, building, cache, judgeVars,
                   spc, updates, scans, dpc, drafts, rpc, reads, rstart, rkey, rsnap>>
ScanStart ==
    /\ cpc = "acquire" /\ Acquire /\ cpc' = "idle"
    /\ UNCHANGED <<settings, sver, judgments, post, jver, Screening, used, refreshed, flying, sent, again, building, cache, jrows, jcur,
                   jjob, jcalls, jbefore, jpass, jtodo, jsnap, jkind, jskip, jjev, spc, updates, scans, dpc, drafts, rpc, reads, rstart, rkey,
                   rsnap>>
Scan == ScanPublish \/ ScanDone \/ ScanMark \/ ScanStart

-----------------------------------------------------------------------------
(* The judge thread, judge.run (488-498) around judge.judge (427-485) *)
Go(s, pc) == jpc' = [jpc EXCEPT ![s] = pc]
Others == <<spc, updates, cpc, scans, dpc, drafts, rpc, reads, rstart, rkey, rsnap>>
Files == <<settings, sver, judgments, post, jver, screens, kver>>
Usage == <<used, refreshed, jevSent>>

\* 491: state['again'] = False; main has no loop and goes straight to judge()
JBegin(s) ==
    /\ jpc[s] = "begin" /\ Go(s, "screen")
    /\ again' = IF Fixed THEN FALSE ELSE again
    /\ UNCHANGED <<Files, Usage, flying, sent, running, building, cache, jrows, jcur, jjob, jcalls, jbefore, jpass,
                   jtodo, jsnap, jkind, jskip, jjev, Others>>

\* 429-430 into judge.screen (301-339): with the judge on, one Jev call per role whose screen is not of its current
\* posting, until Jev's own daily cap (llm.decide, llm.py:331-371); each answer may or may not skip the read. The workers
\* reserve a slot under store.lock as llm.ask does, so their calls are one step each here; each worker writes its own
\* answer as one row. It ends with the feed
\* screened, which makes this run's pool the screen's (judge.screening, judge.py:347-351), or stopped by the cap
JScreen(s) ==
    /\ jpc[s] = "screen"
    /\ LET due == {j \in Jobs : screens[j].post # post[j]} IN
         IF settings.enabled /\ due # {} /\ jevSent < JevCap
           THEN \E j \in due, skip \in BOOLEAN, good \in BOOLEAN :
                  /\ screens' = [screens EXCEPT ![j] = [post |-> post[j], skip |-> skip, good |-> good]]
                  /\ kver' = kver + 1 /\ jevSent' = jevSent + 1
                  /\ UNCHANGED <<jpc, jjev>>
           ELSE /\ Go(s, "pool") /\ UNCHANGED Screening
                /\ jjev' = [jjev EXCEPT ![s] = settings.enabled /\ due = {}]
    /\ UNCHANGED <<settings, sver, judgments, post, jver, used, refreshed, flying, sent, running, again, building, cache, jrows, jcur,
                   jjob, jcalls, jbefore, jpass, jtodo, jsnap, jkind, jskip, Others>>

\* 431 and 482: pool() is server.judge_pool, which reads scored.current (server.py:112) and the postings as they are
\* now, leaving out the roles whose screen skips the read (114) and, with this run's pool from the screen, those it rates
\* below good (115-117); one step here, as the request thread below models scored.current line by line
Pool(s, next) ==
    /\ building = "none"
    /\ cache' = [claims |-> [j |-> jver, k |-> kver, s |-> sver], snap |-> [j |-> jver, k |-> kver, s |-> sver]]
    /\ jsnap' = [jsnap EXCEPT ![s] = post]
    /\ jskip' = [jskip EXCEPT ![s] = {j \in Jobs : Skipped(j) \/ (jjev[s] /\ ScreenedOut(j))}]
    /\ Go(s, next)
    /\ UNCHANGED <<Files, Usage, flying, sent, running, again, building, jrows, jcur, jjob, jcalls, jbefore, jpass,
                   jtodo, jkind, jjev, Others>>
JPool(s) == jpc[s] = "pool" /\ Pool(s, "load")
JRepool(s) == jpc[s] = "repool" /\ Pool(s, "pass")

\* 432-436: current = llm.load(); not usable returns 0
JLoad(s) ==
    /\ jpc[s] = "load"
    /\ jcur' = [jcur EXCEPT ![s] = settings]
    /\ Go(s, IF settings.enabled THEN "rows" ELSE "finally")
    /\ UNCHANGED <<Files, Usage, flying, sent, running, again, building, cache, jrows, jjob, jcalls, jbefore, jpass,
                   jtodo, jsnap, jkind, jskip, jjev, Others>>

\* 438-439: rows = load() (under store.lock, 244-251); calls = 0
JRows(s) ==
    /\ jpc[s] = "rows"
    /\ jrows' = [jrows EXCEPT ![s] = judgments]
    /\ jcalls' = [jcalls EXCEPT ![s] = 0] /\ jpass' = [jpass EXCEPT ![s] = 1]
    /\ Go(s, "pass")
    /\ UNCHANGED <<Files, Usage, flying, sent, running, again, building, cache, jcur, jjob, jbefore, jtodo, jsnap, jkind,
                   jskip, jjev, Others>>

\* 441-443: each pass starts with before = calls and walks the pool, which holds no skipped role
JPass(s) ==
    /\ jpc[s] = "pass"
    /\ jbefore' = [jbefore EXCEPT ![s] = jcalls[s]] /\ jtodo' = [jtodo EXCEPT ![s] = Jobs \ jskip[s]]
    /\ Go(s, "next")
    /\ UNCHANGED <<Files, Usage, flying, sent, running, again, building, cache, jrows, jcur, jjob, jcalls, jpass, jsnap,
                   jkind, jskip, jjev, Others>>

\* 443-455: per posting, settings are read again (445-446); a read that is not due is skipped, and so is a refresh once
\* the day's judge-refresh calls reach the slice (447-450; main had no slice); a switched-off judge returns (453-455).
\* The per-run limit of 436 is config['calls'] = 120, never reached before the daily cap here (Cap < 120)
JNext(s) ==
    /\ jpc[s] = "next"
    /\ \/ /\ jtodo[s] = {} /\ Go(s, "endpass")
          /\ UNCHANGED <<jcur, jjob, jtodo, jkind>>
       \/ \E j \in jtodo[s] :
            LET kind == Due(jrows[s][j], jsnap[s][j]) IN
            /\ jcur' = [jcur EXCEPT ![s] = settings]
            /\ IF kind = "none" \/ (Reuse /\ kind = "refresh" /\ refreshed >= Slice)
                 THEN jtodo' = [jtodo EXCEPT ![s] = @ \ {j}] /\ Go(s, "next") /\ UNCHANGED <<jjob, jkind>>
                 ELSE /\ jjob' = [jjob EXCEPT ![s] = j] /\ jkind' = [jkind EXCEPT ![s] = kind] /\ UNCHANGED jtodo
                      /\ Go(s, IF settings.enabled THEN "ask" ELSE "finally")
    /\ UNCHANGED <<Files, Usage, flying, sent, running, again, building, cache, jrows, jcalls, jbefore, jpass, jsnap,
                   jskip, jjev, Others>>

\* 456-459 into llm.ask: the cap check, llm.py:296-300 (Fixed: under the lock, reserving a slot); a refusal raises
\* Unavailable and the run returns (462-465). llm.waiting, a provider that said it cannot answer until a time, refuses the same
\* way before a slot is taken; it only removes calls, so it is left out
JAsk(s) ==
    /\ jpc[s] = "ask"
    /\ IF Exhausted
         THEN Go(s, "finally") /\ UNCHANGED <<flying, sent, jcalls>>
         ELSE /\ flying' = IF Fixed THEN flying + 1 ELSE flying
              /\ sent' = sent + 1 /\ jcalls' = [jcalls EXCEPT ![s] = @ + 1]
              /\ Go(s, "call")
    /\ UNCHANGED <<Files, Usage, running, again, building, cache, jrows, jcur, jjob, jbefore, jpass, jtodo, jsnap, jkind,
                   jskip, jjev, Others>>

\* the provider answers and record() adds the call and its feature (judge-new or judge-refresh) under the lock
\* (llm.py:256-268, called at 313); Fixed releases the slot in the same critical section, 308-313
JCall(s) ==
    /\ jpc[s] = "call" /\ used' = used + 1
    /\ refreshed' = IF jkind[s] = "refresh" THEN refreshed + 1 ELSE refreshed
    /\ flying' = IF Fixed THEN flying - 1 ELSE flying
    /\ Go(s, "save")
    /\ UNCHANGED <<Files, jevSent, sent, running, again, building, cache, jrows, jcur, jjob, jcalls, jbefore, jpass, jtodo, jsnap,
                   jkind, jskip, jjev, Others>>

\* 456 and 477-478: rows[job] = row, stored under the candidate fingerprint of the settings read at 445 and the posting
\* from the pool; save() writes that one row in a transaction, so no other read is touched and a crash loses only the
\* read in progress
JSave(s) ==
    /\ jpc[s] = "save"
    /\ LET row == [ctx |-> jcur[s].ctx, post |-> jsnap[s][jjob[s]]] IN
         /\ jrows' = [jrows EXCEPT ![s][jjob[s]] = row]
         /\ judgments' = [judgments EXCEPT ![jjob[s]] = row]
    /\ jver' = jver + 1
    /\ jtodo' = [jtodo EXCEPT ![s] = @ \ {jjob[s]}]
    /\ Go(s, "next")
    /\ UNCHANGED <<settings, sver, post, screens, kver, Usage, flying, sent, running, again, building, cache, jcur, jjob, jcalls,
                   jbefore, jpass, jsnap, jkind, jskip, jjev, Others>>

\* 480-482: a pass that called nothing ends the run, as does the last of config['passes']
JEndPass(s) ==
    /\ jpc[s] = "endpass"
    /\ IF jcalls[s] = jbefore[s] \/ jpass[s] = Passes
         THEN Go(s, "finally") /\ UNCHANGED jpass
         ELSE Go(s, "repool") /\ jpass' = [jpass EXCEPT ![s] = @ + 1]
    /\ UNCHANGED <<Files, Usage, flying, sent, running, again, building, cache, jrows, jcur, jjob, jcalls, jbefore,
                   jtodo, jsnap, jkind, jskip, jjev, Others>>

\* a thread's locals are dropped when its run ends, so ended runs do not multiply states
Clear(s) ==
    /\ jrows' = [jrows EXCEPT ![s] = [j \in Jobs |-> Unread]]
    /\ jcur' = [jcur EXCEPT ![s] = [ctx |-> 0, enabled |-> FALSE]]
    /\ jjob' = [jjob EXCEPT ![s] = CHOOSE j \in Jobs : TRUE]
    /\ jcalls' = [jcalls EXCEPT ![s] = 0] /\ jbefore' = [jbefore EXCEPT ![s] = 0] /\ jpass' = [jpass EXCEPT ![s] = 0]
    /\ jtodo' = [jtodo EXCEPT ![s] = {}]
    /\ jsnap' = [jsnap EXCEPT ![s] = [j \in Jobs |-> 0]] /\ jkind' = [jkind EXCEPT ![s] = "new"]
    /\ jskip' = [jskip EXCEPT ![s] = {}] /\ jjev' = [jjev EXCEPT ![s] = FALSE]

\* 494-496: finally releases the lock; main's thread ends here
JFinally(s) ==
    /\ jpc[s] = "finally" /\ running' = FALSE
    /\ Go(s, IF Fixed THEN "recheck" ELSE "none")
    /\ Clear(s)
    /\ UNCHANGED <<Files, Usage, flying, sent, again, building, cache, Others>>

\* 497: if not state['again'] or not running.acquire(blocking=False): return
JRecheck(s) ==
    /\ jpc[s] = "recheck" /\ Go(s, IF again THEN "reacquire" ELSE "none")
    /\ UNCHANGED <<Files, Usage, flying, sent, running, again, building, cache, jrows, jcur, jjob, jcalls, jbefore,
                   jpass, jtodo, jsnap, jkind, jskip, jjev, Others>>
JReacquire(s) ==
    /\ jpc[s] = "reacquire"
    /\ IF running THEN Go(s, "none") /\ UNCHANGED running ELSE running' = TRUE /\ Go(s, "begin")
    /\ UNCHANGED <<Files, Usage, flying, sent, again, building, cache, jrows, jcur, jjob, jcalls, jbefore, jpass, jtodo,
                   jsnap, jkind, jskip, jjev, Others>>

Judge(s) == JBegin(s) \/ JScreen(s) \/ JPool(s) \/ JLoad(s) \/ JRows(s) \/ JPass(s) \/ JNext(s) \/ JAsk(s) \/ JCall(s)
            \/ JSave(s) \/ JEndPass(s) \/ JRepool(s) \/ JFinally(s) \/ JRecheck(s) \/ JReacquire(s)

-----------------------------------------------------------------------------
(* Another caller of llm.ask on the same provider, e.g. a draft thread (drafts.start) or "Ask for an edit" *)
DAsk ==
    /\ dpc = "idle" /\ drafts < MaxDrafts /\ drafts' = drafts + 1
    /\ IF Exhausted
         THEN UNCHANGED <<dpc, flying, sent>>
         ELSE /\ flying' = IF Fixed THEN flying + 1 ELSE flying
              /\ sent' = sent + 1 /\ dpc' = "call"
    /\ UNCHANGED <<Files, Usage, running, again, building, cache, judgeVars, spc, updates, cpc, scans, rpc, reads,
                   rstart, rkey, rsnap>>
DCall ==
    /\ dpc = "call" /\ used' = used + 1 /\ dpc' = "idle"
    /\ flying' = IF Fixed THEN flying - 1 ELSE flying
    /\ UNCHANGED <<Files, refreshed, jevSent, sent, running, again, building, cache, judgeVars, spc, updates, cpc, scans, drafts, rpc, reads,
                   rstart, rkey, rsnap>>
Draft == DAsk \/ DCall

-----------------------------------------------------------------------------
(* A request thread in scored.current (scored.py:39-64), e.g. GET /today. rstart records the writes already
   acknowledged when the request arrived *)
R(pc) == rpc' = pc
RUnchanged == <<Files, Usage, flying, sent, running, again, judgeVars, spc, updates, cpc, scans, dpc, drafts, reads>>

RBegin ==
    /\ rpc = "idle" /\ reads < MaxReads /\ reads' = reads + 1
    /\ rstart' = [j |-> jver, k |-> kver, s |-> sver] /\ R("digestJ")
    /\ UNCHANGED <<Files, Usage, flying, sent, running, again, building, cache, judgeVars, spc, updates, cpc, scans,
                   dpc, drafts, rkey, rsnap>>
\* 43-44: the stamps of claims(), in order: judgments, screens, then llm-settings.json, outside the lock
RDigestJ == rpc = "digestJ" /\ rkey' = [rkey EXCEPT !.j = jver] /\ R("digestK")
            /\ UNCHANGED <<RUnchanged, building, cache, rstart, rsnap>>
RDigestK == rpc = "digestK" /\ rkey' = [rkey EXCEPT !.k = kver] /\ R("digestS")
            /\ UNCHANGED <<RUnchanged, building, cache, rstart, rsnap>>
RDigestS == rpc = "digestS" /\ rkey' = [rkey EXCEPT !.s = sver] /\ R("wait")
            /\ UNCHANGED <<RUnchanged, building, cache, rstart, rsnap>>
\* 45: with building
RWait == rpc = "wait" /\ building = "none" /\ building' = "request" /\ R("check")
         /\ UNCHANGED <<RUnchanged, cache, rstart, rkey, rsnap>>
\* 56: a matching key serves the cached snapshot (64)
RCheck ==
    /\ rpc = "check"
    /\ IF cache.claims = rkey THEN rsnap' = cache.snap /\ R("done") ELSE R("loadS") /\ UNCHANGED rsnap
    /\ UNCHANGED <<RUnchanged, building, cache, rstart, rkey>>
\* 60: judge.apply reads llm.load() (judge.py:387), then the reads and the screens (judge.py:390-391), each under store.lock
RLoadS == rpc = "loadS" /\ rsnap' = [rsnap EXCEPT !.s = sver] /\ R("loadJ")
          /\ UNCHANGED <<RUnchanged, building, cache, rstart, rkey>>
RLoadJ == rpc = "loadJ" /\ rsnap' = [rsnap EXCEPT !.j = jver] /\ R("loadK")
          /\ UNCHANGED <<RUnchanged, building, cache, rstart, rkey>>
RLoadK == rpc = "loadK" /\ rsnap' = [rsnap EXCEPT !.k = kver] /\ R("store")
          /\ UNCHANGED <<RUnchanged, building, cache, rstart, rkey>>
\* 63: cache.update(claims=second, snapshot=...)
RStore == rpc = "store" /\ cache' = [claims |-> rkey, snap |-> rsnap] /\ R("done")
          /\ UNCHANGED <<RUnchanged, building, rstart, rkey, rsnap>>
\* 64: the snapshot is returned and building released
RDone ==
    /\ rpc = "done" /\ building' = "none" /\ R("idle")
    /\ rstart' = [j |-> 0, k |-> 0, s |-> 0] /\ rkey' = [j |-> 0, k |-> 0, s |-> 0] /\ rsnap' = [j |-> 0, k |-> 0, s |-> 0]
    /\ UNCHANGED <<RUnchanged, cache>>
Request == RBegin \/ RDigestJ \/ RDigestK \/ RDigestS \/ RWait \/ RCheck \/ RLoadS \/ RLoadJ \/ RLoadK \/ RStore \/ RDone

-----------------------------------------------------------------------------
Finished ==
    /\ \A s \in Slots : jpc[s] = "none"
    /\ spc = "idle" /\ updates = MaxUpdates /\ cpc = "idle" /\ scans = MaxScans
    /\ dpc = "idle" /\ drafts = MaxDrafts /\ rpc = "idle" /\ reads = MaxReads
Done == Finished /\ UNCHANGED vars

Next == (\E s \in Slots : Judge(s)) \/ Settings \/ Scan \/ Draft \/ Request \/ Done

Fairness ==
    /\ \A s \in Slots : WF_vars(Judge(s))
    /\ WF_vars(Settings) /\ WF_vars(Scan) /\ WF_vars(Draft) /\ WF_vars(Request)

Spec == Init /\ [][Next]_vars /\ Fairness

-----------------------------------------------------------------------------
TypeOK ==
    /\ settings \in [ctx : 0..MaxUpdates, enabled : BOOLEAN]
    /\ judgments \in [Jobs -> {Unread} \cup [ctx : 0..MaxUpdates, post : 0..2 * MaxScans]]
    /\ screens \in [Jobs -> {NoScreen} \cup [post : 0..2 * MaxScans, skip : BOOLEAN, good : BOOLEAN]] /\ jevSent \in 0..JevCap
    /\ post \in [Jobs -> 0..2 * MaxScans] /\ refreshed \in 0..used
    /\ running \in BOOLEAN /\ again \in BOOLEAN /\ building \in {"none", "request"}
    /\ flying \in 0..2 /\ used \in Nat /\ sent \in Nat

\* judge.start never runs two judges at once: a thread past its finally (494-497) holds nothing, and whoever judges
\* holds judge.running
Judging == {s \in Slots : jpc[s] \notin {"none", "recheck", "reacquire"}}
NoDoubleStart == Cardinality(Judging) <= 1 /\ (Judging # {} => running)

\* no more calls reach the provider in a day than the cap allows
CapHeld == sent <= Cap

\* a request served after a judgment or settings write was acknowledged reflects it
NoStaleFeed == rpc = "done" => rsnap.j >= rstart.j /\ rsnap.k >= rstart.k /\ rsnap.s >= rstart.s

\* the cache never labels a snapshot with digests newer than what it was built from
CacheSound == cache.snap.j >= cache.claims.j /\ cache.snap.k >= cache.claims.k /\ cache.snap.s >= cache.claims.s

\* no more Jev calls in a day than its own cap allows
JevCapHeld == jevSent <= JevCap

\* a role left out of the pool when it was taken, because its screen skipped it or, in a pool from the screen, rated it
\* below good, never reaches the generative read
SkipHeld == \A s \in Slots : jpc[s] \in {"ask", "call", "save"} => jjob[s] \notin jskip[s]

\* refreshes of reads that still rank take at most the day's slice of the calls
SliceHeld == refreshed <= Slice

\* a role with a read keeps ranking with one while it waits to be read again
ReadsKept == [][\A j \in Jobs : Shown(j) => Shown(j)']_vars

\* once the starts stop, the judge stops, and with the judge on every job carries a read of its current posting under
\* the current settings, unless the day's cap is spent, for a read that is only stale the day's refresh slice is, or
\* a role never read has a screen of its current posting that skips the read, or a screen of its current posting rates it
\* below good (the last run's pool came from the screen, or the role was read anyway)
Settled ==
    /\ ~running
    /\ settings.enabled => \A j \in Jobs : \/ /\ judgments[j].post = post[j]
                                              /\ judgments[j].ctx = settings.ctx \/ (Reuse /\ refreshed >= Slice)
                                           \/ used >= Cap
                                           \/ Skipped(j)
                                           \/ ScreenedOut(j)
Quiescence == <>[]Settled
=============================================================================
