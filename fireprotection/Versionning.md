# Interface Versioning and Compatibility Analysis

## Scope and evidence

This report analyzes the `icd-fireprotection` model, including `tools/icdlib/`,
the KDL interfaces and templates, `releases/`, generated code and
`Wind_Turbine_ICD_SysMLv2.md` §9. Findings below are based on repository
inspection and mutation experiments performed on throw-away copies of the
model. No mutation experiment was applied to the source model.

The reported baseline at the time of that analysis was:

```text
icd validate: 0 errors, 0 warnings
icd check:    passed
```

The working tree may have changed since that baseline; rerun validation before
using this as a statement of current model status.

- ✅ **Observed:** directly read in the implementation or confirmed by a run.
- ⚠️ **Limitation:** a gap, assumption or unimplemented behavior.
- 💡 **Recommendation:** proposed future-state behavior.

## Executive summary

- Contract changes are classified using templates and frozen snapshots, but
  missing snapshots and edited snapshot bodies are not reliably detected.
- Required-item snapshots duplicate provider contract attributes. This couples
  provider changes to consumer releases, even when the consumer's declaration
  did not change.
- Versions are syntactically allowed to have three components, but comparisons
  discard PATCH. Patch releases therefore do not work as expected.
- Dependencies are checked against the current working tree, not a selected
  released provider version. This prevents independent release cycles.
- External required items and facade promotions are not fully version-pinned
  or resolved. The generated `model.json` is not a compatibility registry.

## 1. Current versioning model

### Version ownership and storage

| Concern | Source | Behavior |
|---|---|---|
| Interface identity and version | `Interface.kdl`, e.g. `version="1.1.0"` on `IFireSuppressionVariant3` | The provider-owned version is exposed by `Interface.version` in `tools/icdlib/model.py`. |
| Consumer minimum | `requires interface="..." version="1.0"`; inheritance uses `extends-version="1.0"` | `Validator.interface()` in `tools/icdlib/validate.py` resolves the interface and calls `compatible()`. |
| Frozen contract | `releases/<fully.qualified.interface>@<version>.contract.kdl` | Loaded and compared by `snapshots_for()` and `check_interface()` in `tools/icdlib/compat.py`. |
| Release history | `Versioning.kdl` | Present for `IFireSuppressionVariant3`, but not the other four interfaces. Its entries are only partially validated. |
| Architecture version | `Architecture.kdl` node `version=` | Checked for format and element `since` consistency; independent of interface releases. |
| Element lifecycle metadata | `since`, `deprecated`, `removal` in element KDL | Validated by VER002/VER003; not a substitute for interface release history. |
| Generated version metadata | Generated component header | `codegen.build_context()` embeds interface version and contract hash. |

✅ The **provider owns** its interface version. A consumer records the minimum
version it was built against. This matches the proposed ownership principle in
`Wind_Turbine_ICD_SysMLv2.md` §9.1.

### Snapshot contents and release lifecycle

`compat.snapshot()` records the interface identity and version, provided and
required items, `extends`, `requires`, referenced types, and hashes for
associated behavior. Contract attributes are selected by `layer="contract"`
in `templates/element-templates.kdl`; binding and documentation attributes
are excluded. The snapshot also includes a SHA-256 hash over the snapshot
content.

At the time of the analysis, `releases/` contained five snapshots:

- `IFireProtection@1.0.0`
- `IFireDetectionVariant1@1.0.0`
- `IFireSuppression@1.0.0`
- `IFireSuppressionVariant3@1.0.0`
- `IFireSuppressionVariant3@1.1.0`

`icd snapshot` refuses to overwrite a snapshot with a different stored hash
unless `--force` is used. It creates a snapshot when none exists; it does not
by itself require that every release have a snapshot.

```text
Create interface
    ↓
Declare initial version in Interface.kdl
    ↓
Run icd snapshot to create releases/<interface>@<version>.contract.kdl
    ↓
Modify the model
    ↓
Run icd diff or icd check to classify changes and validate the bump
    ↓
Update version and, optionally, Versioning.kdl
    ↓
Run icd snapshot for the new version and release through repository process
```

### What `icd check` enforces

`cmd_check()` in `tools/icdlib/cli.py` calls `check_interface()` for every
interface. For each interface, `check_interface()`:

1. Finds a release whose version matches the current version.
2. Compares its stored hash with the current snapshot hash; a difference fails
   with “released … but its contract changed.”
3. If there is no exact snapshot, reports a note, not an error.
4. Finds the highest lower-version snapshot and diffs it against the current
   model.
5. Requires a sufficient bump: MAJOR for major changes, at least the next
   MINOR for minor changes, and no regression for no classified change.

`icd diff <old snapshot> [new snapshot]` uses the same classifier and reports
whether the declared version satisfies the required step.

| Automatically enforced | Not enforced / depends on process |
|---|---|
| Current contract matches a present snapshot of the same version | A snapshot exists for every released interface version |
| Version bump is sufficient relative to the selected lower snapshot | `releases/` is append-only; deleting a release is detected |
| Direct `requires` and `extends-version` satisfy the current provider version | Consumers are notified or impact analysis is complete |
| Required elements belong to a listed required interface (IFC005) | `Versioning.kdl` change descriptions match computed changes |
| Model references, element metadata and several structural rules | CI blocks `--force` or changes to release history |

## 2. Compatibility rules

The implementation is in `tools/icdlib/compat.py`: `diff()`, `_item_diff()`,
`_type_diff()`, `_cls()`, `required_level()` and `bump_ok()`. Attribute rules
are selected from `templates/element-templates.kdl`; unknown attributes
default to MAJOR.

| Change | Classification | Assessment |
|---|---|---|
| Interface identity change; version regression | MAJOR | Appropriate. |
| Add/remove/change `extends` | MINOR when adding a base; MAJOR when changing/removing one | The base version itself is included, so a base-only version bump can trigger a MAJOR on descendants (see §5). |
| Add or raise a `requires` minimum | MAJOR; dropped dependency is NONE | Conservative, but over-classifies a consumer's own dependency update as a break to that consumer's users. |
| Add provided item / optional required item | MINOR | Additive, assuming consumers can ignore optional additions. |
| Add mandatory required item | MAJOR | Every integrator must now provide it. |
| Remove item or change direction | MAJOR | Appropriate for an exposed contract. Deprecated status is noted, not required before removal. |
| Change optionality of required item | Optional→mandatory: MAJOR; mandatory→optional: MINOR | Reasonable provider/consumer contract rule. |
| Rename item (same stable element ID) | MAJOR | Items are keyed by ID; mutation experiment confirmed rename detection. |
| Signal contract attributes such as type, unit, IEC path, timeout, timestamp, IP protection | MAJOR | Conservative; appropriate for most wire-level changes. |
| Range | Widen: MINOR; narrow: MAJOR | Applied the same way to required and provided items, although direction may warrant different semantics. |
| Sample rate | Increase: MINOR; decrease: MAJOR | An increase may overload consumers, so MINOR is not always safe. |
| Resolution | Finer: MINOR; coarser: MAJOR | Appropriate under the stated assumptions. |
| Set-valued attributes (e.g. quality) | Add values: MINOR; remove values: MAJOR | Appropriate if consumers tolerate unknown values. |
| Parameter type, unit, default, access, persistence and audit settings | MAJOR | Conservative; changing a default may be operationally breaking. |
| Command arguments | Remove/change: MAJOR; add with default: MINOR; add without default: MAJOR | Appropriate for signature compatibility. |
| Command preconditions/response | MAJOR | Any text change is treated as contract change; semantics are not parsed. |
| Alarm contract attributes | MAJOR | Includes UUID, shutdown type, categories and timing; panel/log text and binding IDs are NONE. |
| Enum values | Remove or renumber: MAJOR; add: MINOR | Correct for enums that make it into the snapshot. |
| Datatype metadata | MAJOR when snapshotted fields change | `_type_entry()` includes only `kind`, `base` and `unit`, not all ABI-relevant fields. |
| State machine or supervision behavior | MAJOR | Hash-based and intentionally coarse. |
| Unknown attribute | MAJOR | Safe fallback, though it may create false-positive bumps. |

⚠️ Important coverage gaps are detailed in §5: not all enum references,
datatype ABI fields, security settings or facade behavior reach the snapshot.

## 3. Consumer/provider relationships

At the time of analysis, only one KDL `requires` declaration existed:

| Consumer interface | Required interface | Minimum | Current provider |
|---|---|---:|---|
| `IFireSuppressionVariant3` 1.1.0 | `IFireDetectionVariant1` | 1.0 | `FireDetection::Variant1`, 1.0.0 |

Other related relationships:

| Relationship | Provider / resolution |
|---|---|
| `IFireSuppressionVariant3` extends `IFireSuppression` | `extends-version="1.0"`; base currently 1.0.0 |
| `IFireDetectionVariant1` requires external raw smoke-obscuration signal | `Turbine::IoLayer::RawNacelleSmokeObscuration`, declared `external=#true`; no provider is modeled in this example |
| `IFireProtection` facade promotes descendant signals and alarms | No `requires` or provider version pin on promoted items |

✅ `Model.resolve()` in `tools/icdlib/model.py` tries a reference relative to
the current node, then ancestors, then the model root. It returns the first
match; it does not report ambiguous matches.

✅ `compatible()` in `tools/icdlib/validate.py` checks same MAJOR and provider
MINOR greater than or equal to the required MINOR. It validates against the
current model version, not a selected released version.

⚠️ Only direct `requires` and `extends` are checked; there is no transitive
compatibility calculation. `effective_items()` inherits base interface items,
but facades do not inherit dependency pins. `Variants.kdl` validates feature
availability and variant nodes; variants do not otherwise participate in
version compatibility. The active suppression Variant3 directly depends on
detection Variant1, so changing the detection implementation requires editing
the dependency.

Two separate models exist: interface-level `requires` and signal flows
derived from component ports in `export.connections()`. The implementation
does not validate that these views agree.

## 4. Interface dependency graph

The graph below combines the architecture hierarchy, interfaces, inheritance,
promotions and component signal dependencies.

```text
Turbine (system)
├── IoLayer (not modeled in this example)
│   └── RawNacelleSmokeObscuration (external, unversioned)
└── FireProtection (subsystem)
    ├── IFireProtection 1.0.0 [facade]
    │   ├── provides/promotes FS_SuppressionState,
    │   │   FS_DischargeActive, SuppressionDischarged
    │   │   from FireSuppression
    │   └── provides/promotes FD_DetectorHealth, FireDetected
    │       from FireDetection::Variant1
    ├── FireDetection (function)
    │   └── Variant1 (variant)
    │       └── IFireDetectionVariant1 1.0.0
    │           ├── provides: 5 signals, 2 parameters, 1 command, 2 alarms
    │           └── requires: external RawNacelleSmokeObscuration
    └── FireSuppression (function; variant point FireSuppression)
        ├── IFireSuppression 1.0.0 [variant-neutral base]
        │   └── provides: FS_SuppressionState, FS_DischargeActive,
        │       SuppressionDischarged
        └── Variant3 (active variant)
            └── IFireSuppressionVariant3 1.1.0
                ├── extends IFireSuppression >= 1.0
                ├── provides: inherited base items plus variant-specific
                │   signals, parameters, commands and AgentPressureLowFault
                └── requires IFireDetectionVariant1 >= 1.0
                    ├── FD_NacelleSmokeDetected
                    ├── FD_TowerBaseSmokeDetected (optional)
                    ├── FD_NacelleHeatAlarm
                    └── FD_DetectorHealth
```

The FireSuppression → FireDetection edge crosses sibling functions and is the
only modeled, versioned cross-function dependency. The IoLayer external is
unversioned and unresolved. Facade consumers (for example turbine controller
and SCADA) are outside this model, so their provider selections cannot be
derived.

At analysis time, `exports/model.json` contained four signal connections,
all from FireDetection Variant1 to FireSuppression Variant3. It did not
include interface `requires`, release hashes or interface-level trace data,
so it was insufficient as a compatibility matrix source.

## 5. Compatibility guarantees and mutation findings

The following scenarios were tested on disposable model copies. “Prevented”
means the command returned a failing status or validation error.

| Scenario | Detected today? | Prevented? | Risk / observation |
|---|---|---|---|
| Provider stops providing a required signal | Yes: IFC005 | Yes | Good direct validation. |
| Required signal renamed, references updated | Yes: RENAMED MAJOR; behavior hashes may also change | Yes | Stable IDs make this detectable. |
| Quality set shrunk | Yes: MAJOR | Yes | Good for the tested attribute. |
| Released range narrowed | Yes: MAJOR / frozen-release mismatch | Yes | Good when the baseline snapshot remains. |
| Alarm `shutdown-type` changed | Yes: MAJOR | Yes | Also changes facade contract. |
| Alarm `paneltext` changed | No | No | Deliberately documentation-layer/NONE; operational text changes may still need review. |
| Command argument type or response text changed | Yes: MAJOR | Yes | Tested. |
| Used datatype unit changed | Yes: TYPE-CHANGED | Yes | Only for fields represented in the type snapshot. |
| `UnitKind` enum value renumbered | No | No | Enums referenced via attributes such as unit/quality/access are not necessarily collected into snapshot `types`. |
| Datatype C++ `cpp` spelling changed | No | No | `_type_entry()` omits `cpp`; ABI/code-generation impact is not guarded. |
| State-machine transition changed | Yes: BEHAVIOR MAJOR | Yes | Hash is coarse, not a semantic diff. |
| Facade-level `FireProtectionMode` behavior changed | Not in its snapshot | No | Snapshot behavior is collected from components implementing that interface; the facade has no component. |
| Provider MAJOR bump with consumer pin unchanged | Yes: VER010 | Yes | Fails validation before compatibility diff; all consumers must move together. |
| External required signal names a nonexistent provider | No | No | External references only require a type; no provider registry check exists. |
| Entire `releases/` directory removed | No | No | Missing snapshots are notes, so `icd check` passes. |
| Snapshot body edited but stored `hash` left intact | No | No | Loader trusts stored hash rather than recomputing it from body. |
| Patch bump with unchanged contract (1.0.0→1.0.1) | Incorrectly treated as changed release | No | `vtuple()` discards PATCH while snapshot hash includes version. |

### Provider/consumer snapshot coupling

✅ A provider signal update that increased `sampleRateHz` and correctly bumped
FireDetection from 1.0.0 to 1.1.0 also changed the copied contract attributes
in the consumer's `required` interface snapshot. `icd check` then failed the
released FireSuppression Variant3 consumer. Bumping the consumer to 1.2.0 and
adding a release entry made the experiment pass. Thus, provider changes can
force consumer releases even when the consumer did not change its declaration.

The same copy-based coupling applies to facade promotions: a promoted
descendant's contract change can make the facade's frozen snapshot differ.

### Inheritance version coupling

✅ Bumping the neutral `IFireSuppression` base from 1.0.0 to 1.1.0 without
changing its contract caused `IFireSuppressionVariant3` to fail with
`IF-EXTENDS` MAJOR. The snapshot stores the resolved base version; any changed
base-version dictionary is classified as a change. A base-only release can
therefore force MAJOR bumps on derived variants.

### PATCH handling

`VERSION` accepts `MAJOR.MINOR` and `MAJOR.MINOR.PATCH`, but `vtuple()` in
`tools/icdlib/validate.py` retains only the first two numbers. The snapshot
hash includes the original version string. Therefore:

- 1.0.0 and 1.0.1 compare as the same version for sorting and lookup;
- an unchanged contract at 1.0.1 still has a different hash than 1.0.0;
- `snapshots_for()` can return equivalent tuples in filesystem-dependent order,
  and `check_interface()` uses the first exact match;
- `bump_ok()` cannot validate patch increments as distinct versions.

The parsed `scheme="MAJOR.MINOR"` in `Versioning.kdl` does not control this
behavior. Also, a requires pin written as `"1.0.0"` differs in the snapshot
from `"1.0"` because the value is stored verbatim.

## 6. Release management and scale

| Question | Finding |
|---|---|
| Are releases protected? | Present snapshots cannot be overwritten with a different contract unless `--force` is used. Deletion is not detected, and snapshot-body edits are not detected if the stored hash is left unchanged. |
| Can historical releases be modified? | Yes, absent repository/CI policy. `--force` is available. The project has no CI workflow; `Makefile` exposes `make check`. |
| Is release lineage traceable? | Partially. `Versioning.kdl` includes `baseline-of` for Variant3, but those entries are not checked against computed diffs. Snapshots have no parent hash, date or commit reference. |
| Is rollback supported? | A prior model and snapshot can be restored, but the normal comparison path is not a branch-aware release lineage. |
| Are multiple prior releases validated? | No. `check_interface()` compares to one highest lower version, rather than all supported versions or a selected baseline per major line. |

At hundreds of interfaces, the observed design creates these risks:

- **Dependency/version churn:** provider and consumer snapshots are coupled;
  one provider change can fan out into many consumer release bumps.
- **Independent cycles are difficult:** direct dependency validation uses the
  working-tree provider version, not an explicitly selected release.
- **Variant multiplication:** the base-version comparison can ripple across
  every derived interface.
- **Release maintenance is manual:** `Versioning.kdl` exists for only one
  interface and its change notes are not validated.
- **Impact analysis is absent:** there is no reverse index from element to
  dependent interfaces, components, requirements or tests.
- **Resolution ambiguity can grow:** `Model.resolve()` picks the first match
  in its search order without reporting shadowed candidates.
- **Platform selections are absent:** there is no platform release manifest
  declaring the supported interface version set for each turbine variant.
- **Validation is global:** the model is loaded and each interface snapshot
  computed during a full check; there is no changed-interface mode.

The intended N-1 major support policy and platform release axis appear in
`Wind_Turbine_ICD_SysMLv2.md` §9, which labels the strategy as proposed. They
are not implemented in the example tooling.

## 7. Compatibility matrix proposal

### Example matrix

| Provider interface | Provider version | Consumer interface | Required version | Status | Basis |
|---|---:|---|---:|---|---|
| `IFireDetectionVariant1` | 1.0.0 | `IFireSuppressionVariant3` 1.1.0 | 1.0 | Compatible | Same MAJOR; provider MINOR satisfies minimum |
| `IFireSuppression` | 1.0.0 | `IFireSuppressionVariant3` | 1.0 (`extends-version`) | Compatible | Base-interface relationship |
| Descendant providers | Mixed | `IFireProtection` facade | Unspecified | Unpinned | Promotions do not record provider versions |
| `Turbine::IoLayer::RawNacelleSmokeObscuration` | Unknown | `IFireDetectionVariant1` | Unspecified | Unresolved | External item has no modeled provider |

### Data sources and generation

Use:

- `Interface.kdl` for interface identity, versions, `requires`, `extends` and
  provided/required items;
- `releases/` for the immutable set of released contracts;
- `Versioning.kdl` for dates, lineage and human-readable change records, after
  making it machine-validated;
- `Architecture.kdl` and `Variants.kdl` for ownership, active variants and
  hierarchy;
- an extended `exports/model.json` for requires, extends, contract hashes,
  element IDs, traces and component implementations;
- platform/release manifests for each turbine product's supported version set.

💡 Generate a deterministic `interface-compatibility.json` by extracting
provider/consumer edges from `requires`, `extends`, facade promotions and
external items. Resolve each edge to a specific provider release and compare
the declared minimum against that release. Record unresolved and unpinned
edges explicitly rather than omitting them. Include the basis of each
compatibility result and the hashes of the provider and consumer snapshots.

### CI validation

CI should fail when:

1. A dependency resolves to no interface/provider, including external items
   that are required to be modeled.
2. The selected provider release has an incompatible MAJOR or is below the
   consumer's minimum version.
3. A released snapshot body does not hash to its declared hash, or an existing
   release is modified/deleted.
4. A changed released contract lacks a snapshot or has an insufficient
   version bump.
5. A platform manifest selects an unsupported interface combination.
6. A facade promotion has no explicit provider/version policy.

## 8. Future-state architecture and recommendations

### Compatibility and release model

1. **Decouple consumer snapshots from provider payloads.** Represent a
   required item by stable element ID, provider interface identity and the
   consumer's declared minimum. Do not copy the provider's entire contract
   into the consumer's own release hash.
2. **Compare inheritance by declared compatibility.** Store the declared
   `extends-version` rather than the provider's current version and evaluate
   it using the same compatibility policy as `requires`.
3. **Choose and enforce one version scheme.** Either restrict versions to
   MAJOR.MINOR, as the strategy and `Versioning.kdl` scheme say, or implement
   full three-part version tuple comparisons consistently. Normalize version
   strings before snapshot hashing and make release lookup deterministic.
4. **Harden release records.** Recompute the hash from the parsed snapshot
   body. Require snapshots for released versions. Enforce append-only release
   history in CI, restrict `--force`, and record parent version/hash and a
   source commit/tag.
5. **Validate release history.** Compare `Versioning.kdl` change classes and
   baseline lineage against the computed diff. Select comparison baselines
   per supported major line, not merely the highest lower version.
6. **Close contract-coverage gaps.** Snapshot referenced enums, ABI-relevant
   datatype fields and security profile/authorization data. Include
   facade-level behavior. Define which operational text changes require
   review or versioning.
7. **Model external providers and products.** Add a provider registry for
   external items and platform release manifests that pin supported interface
   versions and variant selections.

### Registry and impact analysis

Generate `interface-compatibility.json` as a derived, reviewable artifact with
at least:

```json
{
  "provider": "Turbine::FireProtection::FireDetection::Variant1::IFireDetectionVariant1",
  "version": "1.0.0",
  "contractHash": "sha256:...",
  "consumers": [
    {
      "interface": "Turbine::FireProtection::FireSuppression::Variant3::IFireSuppressionVariant3",
      "requiredVersion": "1.0",
      "status": "compatible"
    }
  ]
}
```

Build a reverse impact index:

```text
Changed interface / element ID
    ↓
Consumers and facade promotions
    ↓
Components implementing affected interfaces
    ↓
Requirements, hazards, behaviors and tests from trace metadata
```

An `icd impact <interface-or-element>` command should report these paths.
Extend `model.json` with dependency edges, contract hashes and traces so the
same model data can drive the registry, impact report and visualizer.

### Suggested CI gates

```text
icd validate
icd gen --check
icd check --strict
icd matrix --fail-on unresolved,incompatible,unpinned
release-history append-only check
platform interface-selection check
```

`--strict` should fail on missing release baselines for released interfaces,
not merely print a note. CI should validate every supported platform/version
combination while allowing consumers to remain on an older compatible
released provider version.

## 9. Findings at a glance

### Strengths ✅

- Clear contract, binding and documentation attribute layers.
- Unknown contract attributes default to MAJOR, and the template says to treat
  uncertain changes as breaking.
- Stable element IDs let the diff detect renames.
- Useful classification exists for ranges, rates, sets, enums, command
  arguments, alarms and behavior.
- Frozen snapshots and generated-code contract hashes provide a good starting
  point for release integrity.
- Tests in `tests/test_icd.py` cover core compatibility and validation rules.

### Weaknesses / missing protections ⚠️

- Provider changes ripple to consumer snapshots; base version changes ripple
  to derived interfaces.
- PATCH is accepted but ignored by version comparisons.
- Missing releases and snapshot-body tampering can pass `icd check`.
- Only one lower release is compared; historical support lines are not
  represented.
- Some enums, datatype ABI fields, security settings and facade behavior are
  outside snapshot coverage.
- External dependencies and facade promotions are unpinned/unresolved.
- No generated compatibility registry, platform manifest or impact analysis
  exists.

### Assumptions ⚠️

- The N-1 major policy and platform release axis are strategy proposals, not
  enforced requirements.
- The repository has no CI workflow; `Makefile` is the available validation
  entry point, so enforcement beyond local `make check` depends on external
  repository policy.
