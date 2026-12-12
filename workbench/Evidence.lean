/- 单次快照读取与报告归属。摘要在本次比较的候选集合中能区分内容，是外部假设。 -/
namespace Evidence

def select {Bytes Digest : Type} [DecidableEq Digest]
    (hash : Bytes → Digest) (expected : Digest) (read : Bytes) : Option Bytes :=
  if hash read = expected then some read else none

theorem exactRead {Bytes Digest : Type} [DecidableEq Digest]
    (hash : Bytes → Digest) (unique : ∀ x y, hash x = hash y → x = y)
    (original read : Bytes) :
    select hash (hash original) read = some read ↔ read = original := by
  unfold select
  split
  · rename_i eq
    exact ⟨fun _ => unique _ _ eq, fun _ => rfl⟩
  · rename_i ne
    exact ⟨fun h => by contradiction, fun h => (ne (congrArg hash h)).elim⟩

/- 报告通过且无违规、定理映射完整、检查通过、明确未过期。 -/
def showProof (report mapped passed : Bool) (stale : Option Bool) : Bool :=
  report && mapped && passed && stale == some false

theorem proofIff (r m p : Bool) (s : Option Bool) :
    showProof r m p s = true ↔ r = true ∧ m = true ∧ p = true ∧ s = some false := by
  simp [showProof, and_assoc]

theorem resultAloneInsufficient :
    ¬ ∃ f : Bool → Bool, ∀ stale : Bool,
      f true = showProof true true true (some stale) := by
  rintro ⟨f, h⟩
  have conflict := (h true).symm.trans (h false)
  contradiction

/- 固定目标声明 Shared.t。只观察报告的短名，无法区分 Shared.t 和 Else.t。 -/
theorem shortNameInsufficient :
    ¬ ∃ f : String → Bool, ∀ reported : String × String,
      f reported.2 = showProof true (reported == ("Shared", "t")) true (some false) := by
  rintro ⟨f, h⟩
  have conflict := (h ("Shared", "t")).symm.trans (h ("Else", "t"))
  contradiction

/- 对已经消歧、声明了模块的一条引用建模。模块用于定位源码，不能当作命名空间。
   declared 取该模块的声明，decode 从同一份字节解析报告。两者的正确性在模型之外。 -/
structure Target where
  sourceModule : String
  fullName : String × String  -- 命名空间、末段

structure Report where
  clean : Bool               -- PASS 且无违规
  names : List (String × String)

section
variable {Bytes Digest : Type} [DecidableEq Digest]
variable (hash : Bytes → Digest) (decode : Bytes → Report)
variable (declared : String → List (String × String)) (target : Target)

/- stale 只表示 A4 输入时效。stamp 是本次写入端传回的唯一有效报告摘要，缺失为 none。 -/
def attributed (passed : Bool) (stale : Option Bool) (stamp : Option Digest)
    (read : Bytes) : Bool :=
  let report := decode read
  let name := target.fullName
  showProof report.clean (decide (name ∈ report.names ∧ name ∈ declared target.sourceModule))
    passed stale && decide (stamp = some (hash read))

/- 只要求本次比较的两个候选字节可区分。写入端摘要与实际落盘路径的后续内容可以不同。 -/
theorem attributedIff (passed : Bool) (stale : Option Bool) (written read : Bytes)
    (separates : hash read = hash written → read = written) :
    attributed hash decode declared target passed stale (some (hash written)) read = true ↔
      read = written ∧ (decode written).clean = true ∧
      target.fullName ∈ (decode written).names ∧ target.fullName ∈ declared target.sourceModule ∧
      passed = true ∧ stale = some false := by
  simp only [attributed, Bool.and_eq_true, proofIff, decide_eq_true_eq, Option.some.injEq]
  constructor
  · rintro ⟨⟨clean, ⟨member, owner⟩, pass, fresh⟩, same⟩
    have eq := separates same.symm
    subst read
    exact ⟨rfl, clean, member, owner, pass, fresh⟩
  · rintro ⟨rfl, clean, member, owner, pass, fresh⟩
    exact ⟨⟨clean, ⟨member, owner⟩, pass, fresh⟩, rfl⟩

theorem reportMismatchDenied (passed : Bool) (stale : Option Bool) (written read : Bytes)
    (separates : hash read = hash written → read = written) (changed : read ≠ written) :
    attributed hash decode declared target passed stale (some (hash written)) read = false := by
  apply Bool.eq_false_iff.mpr
  intro accepted
  exact changed ((attributedIff hash decode declared target passed stale written read separates).mp
    accepted).1

/- 还原字节不能修复过期的输入或补出不存在的回执。恢复后也可用合法新运行的写入值实例化。 -/
theorem legitimateRecovery (written : Bytes)
    (clean : (decode written).clean = true) (member : target.fullName ∈ (decode written).names)
    (owner : target.fullName ∈ declared target.sourceModule) :
    let check := attributed hash decode declared target true
    check (some true) (some (hash written)) written = false ∧
    check (some false) none written = false ∧
    check (some false) (some (hash written)) written = true := by
  refine ⟨by simp [attributed, showProof], by simp [attributed], ?_⟩
  exact (attributedIff hash decode declared target true (some false) written written
    (fun _ => rfl)).mpr ⟨rfl, clean, member, owner, rfl, rfl⟩

/- 若只在退出后观察共享路径，两次历史的文件和摘要都能相同，写入者的原文却不同。
   即使 hash 是单射，这些观测也不足以判断文件是否来自本次写入。 -/
omit [DecidableEq Digest] in
theorem lateCaptureInsufficient (a b : Bytes) (different : a ≠ b) :
    ¬ ∃ policy : Digest → Bytes → Bool, ∀ written seen : Bytes,
      policy (hash seen) seen = true ↔ seen = written := by
  rintro ⟨policy, correct⟩
  exact different ((correct b a).mp ((correct a a).mpr rfl))

end

#print axioms Evidence.attributedIff
#print axioms Evidence.reportMismatchDenied
#print axioms Evidence.legitimateRecovery
#print axioms Evidence.lateCaptureInsufficient

end Evidence
