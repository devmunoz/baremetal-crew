#!/usr/bin/env bash

# Baremetal-Crew Installer Script
# Usage:
#   ./install.sh [target_directory] [options]
# Example:
#   ./install.sh . -y

set -euo pipefail

SCRIPT_SOURCE="${BASH_SOURCE[0]:-}"
if [ -z "${SCRIPT_SOURCE}" ]; then
    RUNNING_STANDALONE=true
    SRC_DIR="standalone (stdin)"
else
    RUNNING_STANDALONE=false
    SRC_DIR="$( cd "$( dirname "${SCRIPT_SOURCE}" )" && pwd )"
    if [ ! -d "${SRC_DIR}/knowledge" ] || [ ! -d "${SRC_DIR}/crew" ] || [ ! -d "${SRC_DIR}/bin" ]; then
        RUNNING_STANDALONE=true
    fi
fi
TARGET_DIR="."
DEPRECATED_INDEX_FLAG=false
YES_TO_ALL=false
CLEAN_V1_CACHE=false
ADOPT_SKILLS=false

CONFIG_RUNTIME="${BMC_RUNTIME:-}"
CONFIG_WORKTREES="${BMC_WORKTREES:-}"
CONFIG_MAX_PING_PONG="${BMC_MAX_PING_PONG:-}"
CONFIG_COMMUNICATION="${BMC_COMMUNICATION:-}"
CONFIG_PR_DEMO_MODE="${BMC_PR_DEMO_MODE:-}"

if [ "${BMC_INDEX_SKILLS:-}" = "true" ]; then
    DEPRECATED_INDEX_FLAG=true
fi

print_help() {
    echo "Baremetal-Crew Installer Script"
    echo
    echo "Usage:"
    echo "  $0 [target_directory] [options]"
    echo
    echo "Options:"
    echo "  -h, --help                 Show this help message and exit"
    echo "  -y, --yes                  Automatic yes to prompts (non-interactive friendly)"
    echo "  --runtime <docker|local>   Set target runtime environment (default: docker)"
    echo "  --worktrees                Enable git worktree workspace isolation (default: false)"
    echo "  --no-worktrees             Disable git worktree workspace isolation"
    echo "  --max-ping-pong <N>        Set max ping-pong retries between Dev/QA (default: 3)"
    echo "  --communication <mode>     Set communication mode (direct|ste100|caveman, default: direct)"
    echo "  --pr-demo-mode <mode>      Set DEMO placement in PRs (embed|reference|minimal, default: embed)"
    echo "  --clean-v1-cache           Remove legacy .bmc-stuff/skills-cache/ during v1->v2 migration"
    echo "  --adopt-skills             Re-install matching v1 skills into v2 SHA-pinned management"
    echo
    echo "Environment Variables:"
    echo "  BMC_RUNTIME                Set target runtime (docker/local)"
    echo "  BMC_WORKTREES              Set worktrees enabled (true/false)"
    echo "  BMC_MAX_PING_PONG          Set max ping-pong retries"
    echo "  BMC_COMMUNICATION          Set communication mode (direct/ste100/caveman)"
    echo "  BMC_PR_DEMO_MODE           Set PR DEMO mode (embed/reference/minimal)"
}

require_arg() {
    local flag="$1"
    local val="${2:-}"
    if [ -z "$val" ] || [[ "$val" == -* ]]; then
        echo "Error: Option ${flag} requires a value." >&2
        exit 1
    fi
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        -h|--help)
            print_help
            exit 0
            ;;
        -y|--yes)
            YES_TO_ALL=true
            shift
            ;;
        -i|--index-skills)
            DEPRECATED_INDEX_FLAG=true
            shift
            ;;
        --runtime)
            require_arg "$1" "${2:-}"
            CONFIG_RUNTIME="$2"
            shift 2
            ;;
        --worktrees)
            CONFIG_WORKTREES=true
            shift
            ;;
        --no-worktrees)
            CONFIG_WORKTREES=false
            shift
            ;;
        --max-ping-pong)
            require_arg "$1" "${2:-}"
            CONFIG_MAX_PING_PONG="$2"
            shift 2
            ;;
        --communication)
            require_arg "$1" "${2:-}"
            CONFIG_COMMUNICATION="$2"
            shift 2
            ;;
        --pr-demo-mode)
            require_arg "$1" "${2:-}"
            CONFIG_PR_DEMO_MODE="$2"
            shift 2
            ;;
        --clean-v1-cache)
            CLEAN_V1_CACHE=true
            shift
            ;;
        --adopt-skills)
            ADOPT_SKILLS=true
            shift
            ;;
        -*)
            echo "Error: Unknown option $1" >&2
            echo "Use -h or --help for usage information." >&2
            exit 1
            ;;
        *)
            TARGET_DIR="$1"
            shift
            ;;
    esac
done

mkdir -p "${TARGET_DIR}"
TARGET_DIR="$( cd "${TARGET_DIR}" && pwd )"

echo "============================================="
echo " Installing Baremetal-Crew..."
echo " Source: ${SRC_DIR}"
echo " Target: ${TARGET_DIR}"
echo "============================================="

if [ "${DEPRECATED_INDEX_FLAG}" = true ]; then
    echo "[NOTE] -i/--index-skills bulk cloning was removed in v2."
    echo "       Use '.bmc-stuff/bin/bmc-index-skills list' and 'install <skill>' on demand."
fi

TMP_DOWNLOAD_DIR=""
cleanup_download() {
    if [ -n "${TMP_DOWNLOAD_DIR}" ] && [ -d "${TMP_DOWNLOAD_DIR}" ]; then
        echo "-> Cleaning up temporary files..."
        rm -rf "${TMP_DOWNLOAD_DIR}"
    fi
}
trap cleanup_download EXIT INT TERM

update_manifesto_title() {
    local file="$1"
    local version="$2"
    if [ -f "$file" ]; then
        local tmp_file
        tmp_file=$(mktemp)
        local found=false
        while IFS= read -r raw_line || [ -n "$raw_line" ]; do
            local line
            line=$(echo "$raw_line" | tr -d '\r')
            if [ "$found" = false ] && [ "$line" = "# BAREMETAL-CREW MANIFESTO: THE FRAMEWORK" ]; then
                echo "# BAREMETAL-CREW MANIFESTO: THE FRAMEWORK - ${version}" >> "$tmp_file"
                found=true
            else
                echo "$raw_line" >> "$tmp_file"
            fi
        done < "$file"
        mv "$tmp_file" "$file"
    fi
}

VERSION="unknown"

if [ "${RUNNING_STANDALONE}" = true ]; then
    echo "-> Standalone installation detected. Fetching latest release package..."
    TMP_DOWNLOAD_DIR=$(mktemp -d)
    TARBALL_PATH="${TMP_DOWNLOAD_DIR}/baremetal-crew.tar.gz"
    PUBLIC_URL="${BMC_RELEASE_URL:-https://github.com/devmunoz/baremetal-crew/releases/latest/download/baremetal-crew.tar.gz}"
    if ! curl -L -f -o "${TARBALL_PATH}" "${PUBLIC_URL}"; then
        echo
        echo "Error: Release download failed from ${PUBLIC_URL}." >&2
        exit 1
    fi
    echo "-> Unpacking release package..."
    tar -xzf "${TARBALL_PATH}" -C "${TMP_DOWNLOAD_DIR}"
    SRC_DIR="${TMP_DOWNLOAD_DIR}"
fi

# Detect v1.x -> v2/v3 or v2.x -> v3 migration state
IS_V1_MIGRATION=false
IS_V2_MIGRATION=false
DETECTED_V1_VERSION="unknown"
BACKUP_DIR=""
MATCHED_UNMANAGED_SKILLS=()

if [ -d "${TARGET_DIR}/.bmc-stuff" ]; then
    if [ -f "${TARGET_DIR}/.bmc-stuff/knowledge/VERSION" ]; then
        DETECTED_V1_VERSION=$(tr -d '\r\n' < "${TARGET_DIR}/.bmc-stuff/knowledge/VERSION")
    elif [ -f "${TARGET_DIR}/.bmc-stuff/config.json" ]; then
        DETECTED_V1_VERSION=$(python3 - "${TARGET_DIR}/.bmc-stuff/config.json" <<'PYEOF'
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        print(str(json.load(f).get("version", "unknown")).strip())
except Exception:
    print("unknown")
PYEOF
)
    fi

    HAS_V2_CATALOG=false
    if [ -f "${TARGET_DIR}/.bmc-stuff/knowledge/skills-catalog.json" ] && python3 - "${TARGET_DIR}/.bmc-stuff/knowledge/skills-catalog.json" <<'PYEOF'
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        d = json.load(f)
    sys.exit(0 if int(d.get("version", 0)) >= 2 else 1)
except Exception:
    sys.exit(1)
PYEOF
    then
        HAS_V2_CATALOG=true
    fi

    if [[ "${DETECTED_V1_VERSION}" =~ ^v?[2-9]\. ]]; then
        IS_V1_MIGRATION=false
    elif [ -f "${TARGET_DIR}/.bmc-stuff/knowledge/guardrails.md" ] \
        || [ -f "${TARGET_DIR}/.bmc-stuff/knowledge/principles.md" ] \
        || [ -f "${TARGET_DIR}/.bmc-stuff/knowledge/tech.md" ]; then
        IS_V1_MIGRATION=true
    elif [[ "${DETECTED_V1_VERSION}" =~ ^v?1\. ]]; then
        IS_V1_MIGRATION=true
    elif [ -f "${TARGET_DIR}/.bmc-stuff/config.json" ] && python3 - "${TARGET_DIR}/.bmc-stuff/config.json" <<'PYEOF'
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        d = json.load(f)
    v = str(d.get("version", "")).strip()
    is_v1 = v.startswith("1.") or v.startswith("v1.") or ("tg_auto_check_blueprint" in d)
    sys.exit(0 if is_v1 else 1)
except Exception:
    sys.exit(1)
PYEOF
    then
        IS_V1_MIGRATION=true
    elif [ "${HAS_V2_CATALOG}" = "true" ] && [ -f "${TARGET_DIR}/.bmc-stuff/knowledge/MANIFESTO.md" ]; then
        IS_V1_MIGRATION=false
    elif [ -d "${TARGET_DIR}/.bmc-stuff/skills-cache" ]; then
        IS_V1_MIGRATION=true
    fi
fi

if [ "${IS_V1_MIGRATION}" = "true" ]; then
    REPO_BASENAME=$(basename "${TARGET_DIR}")
    BACKUP_BASE="${BMC_BACKUP_BASE_DIR:-/tmp}"
    BACKUP_DIR="${BACKUP_BASE}/${REPO_BASENAME}-bmc-backup-$(date +%Y%m%d-%H%M%S)"

    if [ -d "${TARGET_DIR}/.agents/skills" ] && [ -f "${SRC_DIR}/knowledge/skills-catalog.json" ]; then
        MATCHED_LIST=$(python3 -c '
import json, os, sys
cat_path, skills_dir = sys.argv[1], sys.argv[2]
try:
    with open(cat_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)
    cat_map = {s["name"].strip().lower(): s["name"].strip() for s in catalog.get("skills", []) if "name" in s}
    for entry in sorted(os.listdir(skills_dir)):
        full = os.path.join(skills_dir, entry)
        if not os.path.isdir(full):
            continue
        if os.path.exists(os.path.join(full, ".bmc-skill.json")):
            continue
        if entry.lower() in cat_map:
            print(cat_map[entry.lower()])
except Exception:
    pass
' "${SRC_DIR}/knowledge/skills-catalog.json" "${TARGET_DIR}/.agents/skills")
        while IFS= read -r matched_skill; do
            [ -n "${matched_skill}" ] && MATCHED_UNMANAGED_SKILLS+=("${matched_skill}")
        done <<< "${MATCHED_LIST}"
    fi

    echo "============================================="
    echo " Baremetal-Crew v1.x -> v2 Migration Detected"
    echo " Target:           ${TARGET_DIR}"
    echo " Detected Version: ${DETECTED_V1_VERSION}"
    echo " Selective Backup: ${BACKUP_DIR}"
    echo "   (backs up crew.db*, config.json, work/, knowledge/; excludes worktrees/ & skills-cache/)"
    [ -d "${TARGET_DIR}/.bmc-stuff/skills-cache" ] && echo " - Found legacy: .bmc-stuff/skills-cache/"
    [ -L "${TARGET_DIR}/bmc-log" ] && echo " - Found legacy symlink: bmc-log"
    [ -L "${TARGET_DIR}/bmc-config" ] && echo " - Found legacy symlink: bmc-config"
    [ -d "${TARGET_DIR}/.agents/skills/tech-guru" ] && echo " - Found retired role: .agents/skills/tech-guru/"
    if [ ${#MATCHED_UNMANAGED_SKILLS[@]} -gt 0 ]; then
        echo " - Unmanaged v1 skills matching v2 catalog: ${MATCHED_UNMANAGED_SKILLS[*]}"
    fi
    echo "============================================="

    if [ -t 0 ] && [ "${YES_TO_ALL}" = "false" ]; then
        read -p "Create backup and migrate from BMC v1.x to v2? [y/N]: " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            echo "Migration aborted by the user."
            exit 0
        fi
    fi

    echo "-> Creating preventive backup at ${BACKUP_DIR}..."
    mkdir -p "${BACKUP_DIR}"
    for item in "config.json" "work" "knowledge"; do
        if [ -e "${TARGET_DIR}/.bmc-stuff/${item}" ]; then
            cp -Rp "${TARGET_DIR}/.bmc-stuff/${item}" "${BACKUP_DIR}/"
        fi
    done
    for db_file in "${TARGET_DIR}/.bmc-stuff/crew.db"*; do
        if [ -e "${db_file}" ]; then
            cp -Rp "${db_file}" "${BACKUP_DIR}/"
        fi
    done
    echo "   Preventive backup created (excluded worktrees/ and skills-cache/)."
else
    if [ -d "${TARGET_DIR}/.bmc-stuff" ]; then
        DB_NEEDS_V3=false
        if [ -f "${TARGET_DIR}/.bmc-stuff/crew.db" ] && python3 - "${TARGET_DIR}/.bmc-stuff/crew.db" <<'PYEOF'
import sqlite3, sys
try:
    conn = sqlite3.connect(sys.argv[1])
    uv = int(conn.execute("PRAGMA user_version;").fetchone()[0])
    conn.close()
    sys.exit(0 if uv < 3 else 1)
except Exception:
    sys.exit(1)
PYEOF
        then
            DB_NEEDS_V3=true
        fi
        if [ ! -f "${TARGET_DIR}/.bmc-stuff/knowledge/templates/TESTPLAN.md" ] || [ "${DB_NEEDS_V3}" = "true" ]; then
            IS_V2_MIGRATION=true
        fi
    fi

    if [ "${IS_V2_MIGRATION}" = "true" ]; then
        if [ -f "${TARGET_DIR}/.bmc-stuff/crew.db" ]; then
            ACTIVE_V2_SLICES=$(python3 - "${TARGET_DIR}/.bmc-stuff/crew.db" <<'PYEOF'
import sqlite3, sys
try:
    conn = sqlite3.connect(sys.argv[1])
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='transitions';")
    if cur.fetchone():
        cur.execute("SELECT DISTINCT UPPER(slice_id) FROM transitions ORDER BY UPPER(slice_id) ASC")
        for (sid,) in cur.fetchall():
            cur.execute("SELECT to_phase FROM transitions WHERE UPPER(slice_id) = ? ORDER BY id DESC LIMIT 1", (sid,))
            row = cur.fetchone()
            if row and row[0].strip().lower() not in ("completed", "aborted"):
                print(f"  - {sid}: {row[0]}")
    conn.close()
except Exception as e:
    print(f"Error inspecting crew.db: {e}", file=sys.stderr)
    sys.exit(2)
PYEOF
)
            if [ -n "${ACTIVE_V2_SLICES}" ]; then
                echo "=============================================" >&2
                echo " Error: Active BMC v2 slice(s) detected in crew.db" >&2
                echo "${ACTIVE_V2_SLICES}" >&2
                echo " BMC v3.0.0 is a breaking lifecycle upgrade." >&2
                echo " Complete ('bmc-log cbo-sign') or abort ('bmc-log abort') all active slices before upgrading." >&2
                echo " No files were modified." >&2
                echo "=============================================" >&2
                exit 1
            fi
        fi
        REPO_BASENAME=$(basename "${TARGET_DIR}")
        BACKUP_BASE="${BMC_BACKUP_BASE_DIR:-/tmp}"
        BACKUP_DIR="${BACKUP_BASE}/${REPO_BASENAME}-bmc-backup-$(date +%Y%m%d-%H%M%S)"
        echo "============================================="
        echo " Baremetal-Crew v2.x -> v3 Migration Detected"
        echo " Target:           ${TARGET_DIR}"
        echo " Selective Backup: ${BACKUP_DIR}"
        echo "============================================="
        if [ -t 0 ] && [ "${YES_TO_ALL}" = "false" ]; then
            read -p "Create backup and migrate from BMC v2.x to v3? [y/N]: " -n 1 -r
            echo
            if [[ ! $REPLY =~ ^[Yy]$ ]]; then
                echo "Migration aborted by the user."
                exit 0
            fi
        fi
        echo "-> Creating preventive backup at ${BACKUP_DIR}..."
        mkdir -p "${BACKUP_DIR}"
        for item in "config.json" "work" "knowledge"; do
            if [ -e "${TARGET_DIR}/.bmc-stuff/${item}" ]; then
                cp -Rp "${TARGET_DIR}/.bmc-stuff/${item}" "${BACKUP_DIR}/"
            fi
        done
        for db_file in "${TARGET_DIR}/.bmc-stuff/crew.db"*; do
            if [ -e "${db_file}" ]; then
                cp -Rp "${db_file}" "${BACKUP_DIR}/"
            fi
        done
        echo "   Preventive backup created."
    elif [ -t 0 ] && [ "${YES_TO_ALL}" = "false" ]; then
    echo "============================================="
    echo " Baremetal-Crew Installation Information"
    echo " Target: ${TARGET_DIR}"
    echo
    echo " The following changes will be made in the target directory:"
    echo "   - Sync: .bmc-stuff/knowledge/ and .bmc-stuff/bin/"
    echo "   - Sync: .agents/skills/ (primary crew role definitions)"
    echo "   - Initialize or update: AGENTS.md"
    if [ -f "${TARGET_DIR}/.bmc-stuff/config.json" ]; then
        echo "   - Preserve & migrate: .bmc-stuff/config.json"
    else
        echo "   - Initialize: .bmc-stuff/config.json"
    fi
    echo "   - Initialize: .github/pull_request_template.md (if none exists)"
    echo "============================================="
    read -p "Do you want to proceed with the installation? [y/N]: " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Installation aborted by the user."
        exit 0
    fi

    if [ ! -f "${TARGET_DIR}/.bmc-stuff/config.json" ]; then
        read -p "Runtime environment [docker/local] (default: ${CONFIG_RUNTIME:-docker}): " -r input_runtime
        if [ -n "${input_runtime}" ]; then
            CONFIG_RUNTIME="${input_runtime}"
        fi

        read -p "Enable git worktree workspace isolation? [y/N] (default: ${CONFIG_WORKTREES:-false}): " -n 1 -r input_wt
        echo
        if [[ $input_wt =~ ^[Yy]$ ]]; then
            CONFIG_WORKTREES=true
        elif [[ $input_wt =~ ^[Nn]$ ]]; then
            CONFIG_WORKTREES=false
        fi
    fi
    fi
fi

# 1. Create target sandbox directories (preserving existing work/ and crew.db)
echo "-> Creating directories..."
mkdir -p "${TARGET_DIR}/.bmc-stuff/bin"
mkdir -p "${TARGET_DIR}/.bmc-stuff/work"
mkdir -p "${TARGET_DIR}/.agents/skills"

# Determine version
if [ -f "${SRC_DIR}/knowledge/VERSION" ]; then
    VERSION=$(cat "${SRC_DIR}/knowledge/VERSION")
else
    VERSION=$(git -C "${SRC_DIR}" describe --tags --abbrev=0 2>/dev/null || echo "local")
fi

# 2. Cleanly sync Knowledge Base (removes retired v1 docs while preserving work/)
echo "-> Syncing Knowledge Base and templates..."
rm -rf "${TARGET_DIR}/.bmc-stuff/knowledge"
cp -R "${SRC_DIR}/knowledge" "${TARGET_DIR}/.bmc-stuff/knowledge"
update_manifesto_title "${TARGET_DIR}/.bmc-stuff/knowledge/MANIFESTO.md" "${VERSION}"
echo "${VERSION}" > "${TARGET_DIR}/.bmc-stuff/knowledge/VERSION"

# 3. Copy CLI helpers into .bmc-stuff/bin/ and clean legacy v1 root symlinks
echo "-> Installing CLI helpers..."
cp "${SRC_DIR}/bin/bmc-log" "${TARGET_DIR}/.bmc-stuff/bin/bmc-log"
chmod +x "${TARGET_DIR}/.bmc-stuff/bin/bmc-log"
cp "${SRC_DIR}/bin/bmc-index-skills" "${TARGET_DIR}/.bmc-stuff/bin/bmc-index-skills"
chmod +x "${TARGET_DIR}/.bmc-stuff/bin/bmc-index-skills"
cp "${SRC_DIR}/bin/bmc-config" "${TARGET_DIR}/.bmc-stuff/bin/bmc-config"
chmod +x "${TARGET_DIR}/.bmc-stuff/bin/bmc-config"

for legacy_link in "bmc-log" "bmc-config"; do
    link_path="${TARGET_DIR}/${legacy_link}"
    if [ -L "${link_path}" ]; then
        link_target=$(readlink "${link_path}" || true)
        if [[ "${link_target}" == *".bmc-stuff/bin/${legacy_link}" ]]; then
            rm "${link_path}"
            echo "   Removed legacy root symlink: ${legacy_link}"
        fi
    fi
done

# 4. Initialize or migrate Framework Configuration (.bmc-stuff/config.json)
INIT_ARGS=()
[ -n "${CONFIG_RUNTIME}" ] && INIT_ARGS+=(--runtime "${CONFIG_RUNTIME}")
if [ "${CONFIG_WORKTREES}" = "true" ]; then
    INIT_ARGS+=(--worktrees)
elif [ "${CONFIG_WORKTREES}" = "false" ]; then
    INIT_ARGS+=(--no-worktrees)
fi
[ -n "${CONFIG_MAX_PING_PONG}" ] && INIT_ARGS+=(--max-ping-pong "${CONFIG_MAX_PING_PONG}")
[ -n "${CONFIG_COMMUNICATION}" ] && INIT_ARGS+=(--communication "${CONFIG_COMMUNICATION}")
[ -n "${CONFIG_PR_DEMO_MODE}" ] && INIT_ARGS+=(--pr-demo-mode "${CONFIG_PR_DEMO_MODE}")

if [ ! -f "${TARGET_DIR}/.bmc-stuff/config.json" ]; then
    echo "-> Initializing framework configuration..."
    "${TARGET_DIR}/.bmc-stuff/bin/bmc-config" init \
        --version "${VERSION}" \
        --runtime "${CONFIG_RUNTIME:-docker}" \
        $([ "${CONFIG_WORKTREES:-false}" = "true" ] && echo "--worktrees" || echo "--no-worktrees") \
        --max-ping-pong "${CONFIG_MAX_PING_PONG:-3}" \
        --communication "${CONFIG_COMMUNICATION:-direct}" \
        --pr-demo-mode "${CONFIG_PR_DEMO_MODE:-embed}"
else
    echo "-> Existing framework configuration found at .bmc-stuff/config.json."
    "${TARGET_DIR}/.bmc-stuff/bin/bmc-config" set version "${VERSION}" > /dev/null
    if [ ${#INIT_ARGS[@]} -gt 0 ]; then
        echo "   Applying explicit configuration overrides..."
        "${TARGET_DIR}/.bmc-stuff/bin/bmc-config" init "${INIT_ARGS[@]}" > /dev/null
    else
        echo "   Preserved existing settings (migrated schema & version)."
    fi
fi

# 5. Cleanly install primary crew skills and remove retired BMC crew skills
echo "-> Installing primary crew skills to .agents/skills/..."
for crew_dir in "${SRC_DIR}/crew/"*; do
    if [ -d "${crew_dir}" ]; then
        crew_name=$(basename "${crew_dir}")
        dest_skill="${TARGET_DIR}/.agents/skills/${crew_name}"
        rm -rf "${dest_skill}"
        mkdir -p "${dest_skill}"
        cp -R "${crew_dir}/"* "${dest_skill}/"
        python3 - "${dest_skill}/.bmc-skill.json" "${crew_name}" "${VERSION}" <<'PYEOF'
import json, sys
path, name, version = sys.argv[1], sys.argv[2], sys.argv[3]
with open(path, "w", encoding="utf-8") as f:
    json.dump({"name": name, "managed_by": "bmc", "kind": "crew", "version": version}, f, indent=2)
    f.write("\n")
PYEOF
    fi
done

for existing_dir in "${TARGET_DIR}/.agents/skills/"*; do
    if [ ! -d "${existing_dir}" ]; then
        continue
    fi
    skill_name=$(basename "${existing_dir}")
    if [ -d "${SRC_DIR}/crew/${skill_name}" ]; then
        continue
    fi
    is_retired_bmc=false
    if [ -f "${existing_dir}/.bmc-skill.json" ]; then
        if python3 - "${existing_dir}/.bmc-skill.json" <<'PYEOF'
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        d = json.load(f)
    sys.exit(0 if d.get("managed_by") == "bmc" and d.get("kind") == "crew" else 1)
except Exception:
    sys.exit(1)
PYEOF
        then
            is_retired_bmc=true
        fi
    elif [ "${skill_name}" = "tech-guru" ] && [ -f "${existing_dir}/SKILL.md" ] && grep -q "# tech-guru (Advisory Guru Skill)" "${existing_dir}/SKILL.md"; then
        is_retired_bmc=true
    fi

    if [ "${is_retired_bmc}" = true ]; then
        rm -rf "${existing_dir}"
        echo "   Removed retired BMC crew skill: ${skill_name}"
    fi
done

# 6. Initialize or Merge AGENTS.md in the target root
if [ ! -f "${TARGET_DIR}/AGENTS.md" ]; then
    echo "-> Initializing AGENTS.md in target project root..."
    cp "${SRC_DIR}/knowledge/templates/AGENTS.md" "${TARGET_DIR}/AGENTS.md"
else
    echo "-> Existing AGENTS.md found in target root."
    if ! grep -q "Baremetal-Crew" "${TARGET_DIR}/AGENTS.md"; then
        echo "   No Baremetal-Crew reference found. Appending integration block..."
        printf "\n## Baremetal-Crew (BMC) Integration\n*   This project uses the Baremetal-Crew framework.\n*   Refer to [MANIFESTO.md](.bmc-stuff/knowledge/MANIFESTO.md) when executing crew roles or logging slices.\n*   Check active slices with \`.bmc-stuff/bin/bmc-log active\`.\n" >> "${TARGET_DIR}/AGENTS.md"
    else
        echo "   Baremetal-Crew reference already present. Skipping merge."
    fi
fi

# 7. Initialize or preserve Pull Request template in target root
EXISTING_PR_TEMPLATE=""
for tmpl_candidate in \
    "${TARGET_DIR}/.github/pull_request_template.md" \
    "${TARGET_DIR}/.github/PULL_REQUEST_TEMPLATE.md" \
    "${TARGET_DIR}/pull_request_template.md" \
    "${TARGET_DIR}/PULL_REQUEST_TEMPLATE.md" \
    "${TARGET_DIR}/docs/pull_request_template.md" \
    "${TARGET_DIR}/docs/PULL_REQUEST_TEMPLATE.md"; do
    if [ -f "${tmpl_candidate}" ]; then
        EXISTING_PR_TEMPLATE="${tmpl_candidate}"
        break
    fi
done

if [ -z "${EXISTING_PR_TEMPLATE}" ] && [ -d "${TARGET_DIR}/.github/PULL_REQUEST_TEMPLATE" ]; then
    EXISTING_PR_TEMPLATE="${TARGET_DIR}/.github/PULL_REQUEST_TEMPLATE"
fi

if [ -z "${EXISTING_PR_TEMPLATE}" ]; then
    echo "-> Initializing .github/pull_request_template.md in target project..."
    mkdir -p "${TARGET_DIR}/.github"
    cp "${SRC_DIR}/knowledge/templates/PULL_REQUEST_TEMPLATE.md" "${TARGET_DIR}/.github/pull_request_template.md"
else
    echo "-> Existing pull request template found at ${EXISTING_PR_TEMPLATE}. Preserving."
fi

# 8. .gitignore hygiene check (read-only warning, never mutates .gitignore)
MISSING_IGNORES=()
IS_GIT_REPO=false
if git -C "${TARGET_DIR}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    IS_GIT_REPO=true
fi

for pattern in ".bmc-stuff/crew.db" ".bmc-stuff/worktrees/" ".bmc-stuff/skills-cache/"; do
    is_ignored=false
    if [ "${IS_GIT_REPO}" = true ]; then
        probe_path="${pattern}"
        if [[ "${pattern}" == */ ]]; then
            probe_path="${pattern}probe"
        fi
        if git -C "${TARGET_DIR}" check-ignore -q "${probe_path}" 2>/dev/null; then
            is_ignored=true
        fi
    elif [ -f "${TARGET_DIR}/.gitignore" ]; then
        if grep -qF "${pattern}" "${TARGET_DIR}/.gitignore" || grep -qF "${pattern%/}" "${TARGET_DIR}/.gitignore"; then
            is_ignored=true
        fi
    fi
    if [ "${is_ignored}" = false ]; then
        MISSING_IGNORES+=("${pattern}")
    fi
done

if [ ${#MISSING_IGNORES[@]} -gt 0 ]; then
    echo
    echo "[WARNING] The following BMC runtime paths are not ignored in .gitignore:"
    for pat in "${MISSING_IGNORES[@]}"; do
        echo "  ${pat}"
    done
    echo "Add them to ${TARGET_DIR}/.gitignore (plus .bmc-stuff/crew.db-wal and .bmc-stuff/crew.db-shm)."
fi

if [ "${IS_V1_MIGRATION}" = "true" ]; then
    echo
    echo "-> Running post-migration verification..."
    "${TARGET_DIR}/.bmc-stuff/bin/bmc-config" show
    if ! "${TARGET_DIR}/.bmc-stuff/bin/bmc-log" active; then
        echo "[WARNING] bmc-log active failed; restore backup from ${BACKUP_DIR} if needed."
    fi

    if [ -d "${TARGET_DIR}/.bmc-stuff/skills-cache" ]; then
        if [ "${CLEAN_V1_CACHE}" = "true" ]; then
            rm -rf "${TARGET_DIR}/.bmc-stuff/skills-cache"
            echo "-> Removed legacy .bmc-stuff/skills-cache/."
        elif [ -t 0 ] && [ "${YES_TO_ALL}" = "false" ]; then
            read -p "Remove legacy .bmc-stuff/skills-cache/? [y/N]: " -n 1 -r
            echo
            if [[ $REPLY =~ ^[Yy]$ ]]; then
                rm -rf "${TARGET_DIR}/.bmc-stuff/skills-cache"
                echo "-> Removed legacy .bmc-stuff/skills-cache/."
            fi
        else
            echo "[NEXT STEP] Remove legacy cache when ready: rm -rf \"${TARGET_DIR}/.bmc-stuff/skills-cache\""
        fi
    fi

    if [ ${#MATCHED_UNMANAGED_SKILLS[@]} -gt 0 ]; then
        if [ "${ADOPT_SKILLS}" = "true" ]; then
            echo "-> Adopting matching v1 skills into v2 SHA-pinned management..."
            "${TARGET_DIR}/.bmc-stuff/bin/bmc-index-skills" install "${MATCHED_UNMANAGED_SKILLS[@]}" --target "${TARGET_DIR}" --force
        elif [ -t 0 ] && [ "${YES_TO_ALL}" = "false" ]; then
            read -p "Adopt matching v1 skill(s) (${MATCHED_UNMANAGED_SKILLS[*]}) into v2 SHA-pinned management? (requires internet) [y/N]: " -n 1 -r
            echo
            if [[ $REPLY =~ ^[Yy]$ ]]; then
                "${TARGET_DIR}/.bmc-stuff/bin/bmc-index-skills" install "${MATCHED_UNMANAGED_SKILLS[@]}" --target "${TARGET_DIR}" --force
            fi
        else
            echo "[NEXT STEP] Adopt v1 skills into v2 SHA-pinned management: .bmc-stuff/bin/bmc-index-skills install ${MATCHED_UNMANAGED_SKILLS[*]} --force"
        fi
    fi

    echo "[BACKUP] Preventive backup saved at: ${BACKUP_DIR} (remove with 'rm -rf \"${BACKUP_DIR}\"' once verified)."
elif [ "${IS_V2_MIGRATION}" = "true" ]; then
    echo
    echo "-> Running post-migration verification (v2.x -> v3)..."
    "${TARGET_DIR}/.bmc-stuff/bin/bmc-config" show
    if ! "${TARGET_DIR}/.bmc-stuff/bin/bmc-log" active; then
        echo "[WARNING] bmc-log active failed; restore backup from ${BACKUP_DIR} if needed."
    fi
    echo "[BACKUP] Preventive backup saved at: ${BACKUP_DIR} (remove with 'rm -rf \"${BACKUP_DIR}\"' once verified)."
fi

echo
echo "============================================="
echo " Baremetal-Crew successfully installed (Version: ${VERSION})!"
echo " Check '.bmc-stuff/knowledge/MANIFESTO.md' for guidelines."
echo " Events log to '.bmc-stuff/crew.db' via '.bmc-stuff/bin/bmc-log'."
echo "============================================="
