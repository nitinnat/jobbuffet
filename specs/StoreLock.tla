-------------------------------- MODULE StoreLock --------------------------------
(* Read-modify-write of the JSON stores through store.lock (store.py:6-14), the re-entrant lock every writer holds.
   Each write reads the whole file, changes one record and replaces the file through a fixed temporary name
   (resume.save_file, resume.py:25-28; pipeline.save, pipeline.py:128-133; llm.save_private, llm.py:69-74), so two
   unlocked writers of one file can lose a record or collide on its `.tmp`. A record's content is the set of writes
   that reached it and its version.
   Writers modelled, with the lines that hold the lock:
     lead1a, lead1b  POST /leads editing lead r1 from the version the client read: server.py:483-513 (Dashboard.write)
     lead2           POST /leads/r2/event, no version sent: pipeline.post, pipeline.py:467-523
     pref            POST /preferences from the version the client read: server.py:483-513
     pub1, pub2      résumé publish on the base the editor opened: server.publish, server.py:234-242, writing
                     version base + 1 (resume.publish, resume.py:280-298); a restore that updates the targets writes
                     their edit layers (editor.align) inside the same hold, files no other writer here touches
     judgeA, judgeB  the fit judge's two saves of judgments.json, judge.py:191-194, from rows it read at the start of
                     its run (judge.py:260, through load() at 181-188) and kept since. judge.start lets one judge run
                     at a time (JudgeCache.tla), and nothing else writes judgments.json, so it is a single writer.
   Locked = FALSE removes the lock from every writer. *)
EXTENDS Naturals, FiniteSets

CONSTANTS Active, Locked

Writes == {"lead1a", "lead1b", "lead2", "pref", "pub1", "pub2", "judgeA", "judgeB"}
Requests == Active \ {"judgeA", "judgeB"}
Judge == Active \cap {"judgeA", "judgeB"}
Files == {"leads", "preferences", "history", "judgments"}
Recs == {"r1", "r2", "p", "v", "a", "b"}
File == [lead1a |-> "leads", lead1b |-> "leads", lead2 |-> "leads", pref |-> "preferences", pub1 |-> "history",
         pub2 |-> "history", judgeA |-> "judgments", judgeB |-> "judgments"]
Rec == [lead1a |-> "r1", lead1b |-> "r1", lead2 |-> "r2", pref |-> "p", pub1 |-> "v", pub2 |-> "v", judgeA |-> "a",
        judgeB |-> "b"]
Versioned == {"lead1a", "lead1b", "pref", "pub1", "pub2"}

Empty == [r \in Recs |-> [ver |-> 0, by |-> {}]]
NoTmp == [missing |-> TRUE, content |-> Empty]

VARIABLES
    content,    \* each file as last replaced
    tmp,        \* each file's `.tmp`
    holder,     \* store.lock: the thread holding it, or "none"
    pc, base, seen, result,
    jrows       \* the judge's rows, read at the start of its run

vars == <<content, tmp, holder, pc, base, seen, result, jrows>>

Init ==
    /\ content = [f \in Files |-> Empty]
    /\ tmp = [f \in Files |-> NoTmp]
    /\ holder = "none"
    /\ pc = [w \in Active |-> IF w \in Requests THEN "get" ELSE "wait"]
    /\ base = [w \in Active |-> 0]
    /\ seen = [w \in Active |-> Empty]
    /\ result = [w \in Active |-> "pending"]
    /\ jrows = Empty

Go(w, next) == pc' = [pc EXCEPT ![w] = next]

\* the client's earlier GET: an atomic replace means it reads one whole version of the file, without the lock
Get(w) ==
    /\ pc[w] = "get"
    /\ base' = [base EXCEPT ![w] = content[File[w]][Rec[w]].ver]
    /\ Go(w, "lock")
    /\ UNCHANGED <<content, tmp, holder, seen, result, jrows>>

\* judge.py:260 then 181-188: the judge reads its rows under the lock once, at the start of the run
JudgeLoad ==
    /\ "judgeA" \in Active /\ pc["judgeA"] = "wait"
    /\ holder = "none"
    /\ jrows' = content["judgments"]
    /\ pc' = [w \in Active |-> IF w \in Judge /\ pc[w] = "wait" THEN "lock" ELSE pc[w]]
    /\ UNCHANGED <<content, tmp, holder, base, seen, result>>

\* store.locked / with store.lock; the judge saves one posting after the other
Lock(w) ==
    /\ pc[w] = "lock"
    /\ w = "judgeB" => pc["judgeA"] = "done" \/ "judgeA" \notin Active
    /\ IF Locked THEN holder = "none" /\ holder' = w ELSE UNCHANGED holder
    /\ Go(w, "read")
    /\ UNCHANGED <<content, tmp, base, seen, result, jrows>>

\* the read of the whole file (json.loads(path.read_text()), pipeline.load, resume.versions) and the version check
\* (server.py:495-496, pipeline.py:489-490, resume.py:231-233): a stale base answers 409 and writes nothing
Read(w) ==
    /\ pc[w] = "read"
    /\ LET now == IF w \in Judge THEN jrows ELSE content[File[w]] IN
         IF w \in Versioned /\ now[Rec[w]].ver # base[w]
           THEN result' = [result EXCEPT ![w] = "conflict"] /\ Go(w, "unlock") /\ UNCHANGED seen
           ELSE seen' = [seen EXCEPT ![w] = now] /\ Go(w, "tmp") /\ UNCHANGED result
    /\ UNCHANGED <<content, tmp, holder, base, jrows>>

\* tmp.write_bytes(content): the file with this write's record changed, version + 1
Tmp(w) ==
    /\ pc[w] = "tmp"
    /\ LET r == Rec[w]
           new == [seen[w] EXCEPT ![r] = [ver |-> @.ver + 1, by |-> @.by \cup {w}]] IN
         /\ tmp' = [tmp EXCEPT ![File[w]] = [missing |-> FALSE, content |-> new]]
         /\ IF w \in Judge THEN jrows' = new ELSE UNCHANGED jrows
    /\ Go(w, "replace")
    /\ UNCHANGED <<content, holder, base, seen, result>>

\* tmp.replace(path): moves whatever the `.tmp` holds now; if another writer moved it already, FileNotFoundError and a 500
Replace(w) ==
    /\ pc[w] = "replace"
    /\ LET f == File[w] IN
         IF tmp[f].missing
           THEN result' = [result EXCEPT ![w] = "error"] /\ UNCHANGED <<content, tmp>>
           ELSE /\ content' = [content EXCEPT ![f] = tmp[f].content]
                /\ tmp' = [tmp EXCEPT ![f] = NoTmp]
                /\ result' = [result EXCEPT ![w] = "saved"]
    /\ Go(w, "unlock")
    /\ UNCHANGED <<holder, base, seen, jrows>>

\* the response is sent after the lock is released
Unlock(w) ==
    /\ pc[w] = "unlock"
    /\ IF Locked THEN holder' = "none" ELSE UNCHANGED holder
    /\ Go(w, "done")
    /\ seen' = [seen EXCEPT ![w] = Empty]
    /\ UNCHANGED <<content, tmp, base, result, jrows>>

Done == (\A w \in Active : pc[w] = "done") /\ UNCHANGED vars

Next == JudgeLoad \/ Done \/ \E w \in Active : Get(w) \/ Lock(w) \/ Read(w) \/ Tmp(w) \/ Replace(w) \/ Unlock(w)

Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
Saved == {w \in Active : result[w] = "saved"}

\* every write answered as saved is still in its file
NoLostUpdate == \A w \in Saved : w \in content[File[w]][Rec[w]].by

\* two saved edits of one versioned record never started from the same version: the second saw the first
NoSharedBase == \A v, w \in Saved \cap Versioned :
                    v # w /\ File[v] = File[w] /\ Rec[v] = Rec[w] => base[v] # base[w]

\* a record's version counts the saves that reached it: no résumé version number or lead version is given out twice
VersionsCount == \A f \in Files, r \in Recs :
                     content[f][r].ver = Cardinality({w \in Saved : File[w] = f /\ Rec[w] = r})

\* only a lost race on a `.tmp` answers 500, and that never happens under the lock
NoTmpCollision == \A w \in Active : result[w] # "error"
=============================================================================
