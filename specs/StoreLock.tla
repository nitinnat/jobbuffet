-------------------------------- MODULE StoreLock --------------------------------
(* Read-modify-write of the stores through store.lock (store.py), the re-entrant lock every writer holds.
   A store is read whole and what changed is written in one transaction (pipeline.save, resume.record, db.put_document,
   judge.save). The read comes before the transaction, so an unlocked writer can lose a record. SQLite's own write lock is left out: db.transaction takes store.lock first, so it is only ever waited on by another process.
   A record's content is the set of writes that reached it and its version.
   Writers modelled, with the functions that hold the lock:
     lead1a, lead1b  POST /leads editing lead r1 from the version the client read: server.Dashboard.write
     lead2           POST /leads/r2/event, no version sent: pipeline.post
     pref            POST /preferences from the version the client read: server.Dashboard.write
     pub1, pub2      résumé publish on the base the editor opened: server.publish, writing version base + 1
                     (resume.publish) with its PDF, a file no other version uses and gone again if the transaction fails
                     (resume.keeping); a restore that updates the targets writes their edit layers (editor.align) inside
                     the same hold, rows no other writer here touches
     judgeA, judgeB  the fit judge's two saves of judgments (judge.save), from rows it read at the start of its run
                     (judge.load) and kept since. judge.start lets one judge run at a time (JudgeCache.tla), and nothing
                     else writes judgments, so it is a single writer.
   Locked = FALSE removes the lock from every writer. *)
EXTENDS Naturals, FiniteSets

CONSTANTS Active, Locked

Writes == {"lead1a", "lead1b", "lead2", "pref", "pub1", "pub2", "judgeA", "judgeB"}
Requests == Active \ {"judgeA", "judgeB"}
Judge == Active \cap {"judgeA", "judgeB"}
Stores == {"leads", "preferences", "history", "judgments"}
Recs == {"r1", "r2", "p", "v", "a", "b"}
Store == [lead1a |-> "leads", lead1b |-> "leads", lead2 |-> "leads", pref |-> "preferences", pub1 |-> "history",
         pub2 |-> "history", judgeA |-> "judgments", judgeB |-> "judgments"]
Rec == [lead1a |-> "r1", lead1b |-> "r1", lead2 |-> "r2", pref |-> "p", pub1 |-> "v", pub2 |-> "v", judgeA |-> "a",
        judgeB |-> "b"]
Versioned == {"lead1a", "lead1b", "pref", "pub1", "pub2"}

Empty == [r \in Recs |-> [ver |-> 0, by |-> {}]]

VARIABLES
    content,    \* each store as last committed
    holder,     \* store.lock: the thread holding it, or "none"
    pc, base, seen, result,
    jrows       \* the judge's rows, read at the start of its run

vars == <<content, holder, pc, base, seen, result, jrows>>

Init ==
    /\ content = [f \in Stores |-> Empty]
    /\ holder = "none"
    /\ pc = [w \in Active |-> IF w \in Requests THEN "get" ELSE "wait"]
    /\ base = [w \in Active |-> 0]
    /\ seen = [w \in Active |-> Empty]
    /\ result = [w \in Active |-> "pending"]
    /\ jrows = Empty

Go(w, next) == pc' = [pc EXCEPT ![w] = next]

\* the client's earlier GET: db.reading means it reads one whole version of the store, without the lock
Get(w) ==
    /\ pc[w] = "get"
    /\ base' = [base EXCEPT ![w] = content[Store[w]][Rec[w]].ver]
    /\ Go(w, "lock")
    /\ UNCHANGED <<content, holder, seen, result, jrows>>

\* judge.judge through judge.load: the judge reads its rows under the lock once, at the start of the run
JudgeLoad ==
    /\ "judgeA" \in Active /\ pc["judgeA"] = "wait"
    /\ holder = "none"
    /\ jrows' = content["judgments"]
    /\ pc' = [w \in Active |-> IF w \in Judge /\ pc[w] = "wait" THEN "lock" ELSE pc[w]]
    /\ UNCHANGED <<content, holder, base, seen, result>>

\* store.locked / with store.lock; the judge saves one posting after the other
Lock(w) ==
    /\ pc[w] = "lock"
    /\ w = "judgeB" => pc["judgeA"] = "done" \/ "judgeA" \notin Active
    /\ IF Locked THEN holder = "none" /\ holder' = w ELSE UNCHANGED holder
    /\ Go(w, "read")
    /\ UNCHANGED <<content, base, seen, result, jrows>>

\* the read of the whole store (importer.document, pipeline.load, resume.versions) and the version check: a
\* stale base answers 409 and writes nothing
Read(w) ==
    /\ pc[w] = "read"
    /\ LET now == IF w \in Judge THEN jrows ELSE content[Store[w]] IN
         IF w \in Versioned /\ now[Rec[w]].ver # base[w]
           THEN result' = [result EXCEPT ![w] = "conflict"] /\ Go(w, "unlock") /\ UNCHANGED seen
           ELSE seen' = [seen EXCEPT ![w] = now] /\ Go(w, "commit") /\ UNCHANGED result
    /\ UNCHANGED <<content, holder, base, jrows>>

\* the store as read, with this write's record changed, version + 1
Changed(w) == [seen[w] EXCEPT ![Rec[w]] = [ver |-> @.ver + 1, by |-> @.by \cup {w}]]

\* one transaction
Commit(w) ==
    /\ pc[w] = "commit"
    /\ content' = [content EXCEPT ![Store[w]] = Changed(w)]
    /\ result' = [result EXCEPT ![w] = "saved"]
    /\ jrows' = IF w \in Judge THEN Changed(w) ELSE jrows
    /\ Go(w, "unlock")
    /\ UNCHANGED <<holder, base, seen>>

\* the response is sent after the lock is released
Unlock(w) ==
    /\ pc[w] = "unlock"
    /\ IF Locked THEN holder' = "none" ELSE UNCHANGED holder
    /\ Go(w, "done")
    /\ seen' = [seen EXCEPT ![w] = Empty]
    /\ UNCHANGED <<content, base, result, jrows>>

Done == (\A w \in Active : pc[w] = "done") /\ UNCHANGED vars

Next == JudgeLoad \/ Done \/ \E w \in Active : Get(w) \/ Lock(w) \/ Read(w) \/ Commit(w) \/ Unlock(w)

Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
Saved == {w \in Active : result[w] = "saved"}

\* every write answered as saved is still in its store
NoLostUpdate == \A w \in Saved : w \in content[Store[w]][Rec[w]].by

\* two saved edits of one versioned record never started from the same version: the second saw the first
NoSharedBase == \A v, w \in Saved \cap Versioned :
                    v # w /\ Store[v] = Store[w] /\ Rec[v] = Rec[w] => base[v] # base[w]

\* a record's version counts the saves that reached it: no résumé version number or lead version is given out twice
VersionsCount == \A s \in Stores, r \in Recs :
                     content[s][r].ver = Cardinality({w \in Saved : Store[w] = s /\ Rec[w] = r})
=============================================================================
