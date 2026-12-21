import os
import sys
import json
import http.server
import socketserver
import re
from urllib.parse import urlparse, parse_qs

# Data model and store
# We store everything in-memory and persist atomically to disk if requested or on update,
# or keep it purely in memory with atomic file persistence for durability across restarts.

DB_FILE = os.environ.get("EXPOSURE_DB", "/home/hatch/workspace/bounty/dark-factory/seats/builder/exposure.db")

def parse_version(v_str):
    if not isinstance(v_str, str):
        return None
    if not re.match(r'^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$', v_str):
        return None
    parts = list(map(int, v_str.split('.')))
    return tuple(parts)

def compare_versions(v1, v2):
    t1 = parse_version(v1)
    t2 = parse_version(v2)
    if t1 is None or t2 is None:
        return 0
    if t1 < t2:
        return -1
    elif t1 > t2:
        return 1
    return 0

def validate_package(pkg):
    return isinstance(pkg, str) and bool(re.match(r'^[a-z0-9][a-z0-9-]{0,63}$', pkg))

def validate_id(id_val):
    return isinstance(id_val, str) and bool(re.match(r'^[A-Za-z0-9_.:-]{1,64}$', id_val))

class Store:
    def __init__(self, filepath):
        self.filepath = filepath
        self.teams = {} # team_id -> team_dict
        self.deployments = {} # deployment_id -> deployment_dict
        self.tokens = {} # token -> role/info (role: 'feed', 'scanner', 'ops', or {'team_id': ...})
        self.feed_token = None
        self.scanner_token = None
        self.ops_token = None
        self.max_day = 0
        
        self.releases = set() # set of (package, version)
        self.release_details = {} # (package, version) -> day
        self.advisories = {} # advisory_id -> advisory_dict
        self.scans = {} # deployment_id -> scan_dict (day, packages: list of {package, version})
        self.deployment_changes = [] # list of change records or history
        self.deployment_history = {} # deployment_id -> list of {day, criticality, windows}
        self.plans = {} # day -> plan_dict
        self.idempotency_store = {} # (caller_token, key) -> (status, response_body)
        self.idempotency_keys_meta = {} # key -> caller_token (to detect reuse across tokens/callers or check same caller)
        
        # To track changes over days for deployments
        self.deployments_state_history = {} # deployment_id -> sorted list of (day, criticality, windows)
        
        self.load()

    def load(self):
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, 'r') as f:
                    data = json.load(f)
                    self._restore_from_dict(data, initial=False)
            except Exception as e:
                print(f"Error loading db: {e}", file=sys.stderr)

    def save(self):
        data = self._export_to_dict()
        tmp_path = self.filepath + ".tmp"
        with open(tmp_path, 'w') as f:
            json.dump(data, f)
        os.replace(tmp_path, self.filepath)

    def _export_to_dict(self):
        return {
            "teams": list(self.teams.values()),
            "deployments": list(self.deployments.values()),
            "feed_token": self.feed_token,
            "scanner_token": self.scanner_token,
            "ops_token": self.ops_token,
            "max_day": self.max_day,
            "releases": list(self.releases),
            "release_details": {f"{p}/{v}": d for (p, v), d in self.release_details.items()},
            "advisories": self.advisories,
            "scans": self.scans,
            "deployment_history": self.deployment_history,
            "plans": self.plans,
            "idempotency_store": {f"{k[0]}:{k[1]}": v for k, v in self.idempotency_store.items()},
            "idempotency_keys_meta": self.idempotency_keys_meta
        }

    def _restore_from_dict(self, data, initial=False):
        self.teams = {t["team_id"]: t for t in data.get("teams", [])}
        self.deployments = {d["deployment_id"]: d for d in data.get("deployments", [])}
        self.feed_token = data.get("feed_token")
        self.scanner_token = data.get("scanner_token")
        self.ops_token = data.get("ops_token")
        self.max_day = data.get("max_day", 0)
        
        self.releases = set(tuple(r) for r in data.get("releases", []))
        self.release_details = {}
        for k, d in data.get("release_details", {}).items():
            parts = k.split('/', 1)
            if len(parts) == 2:
                self.release_details[(parts[0], parts[1])] = d
                
        self.advisories = data.get("advisories", {})
        self.scans = data.get("scans", {})
        self.deployment_history = data.get("deployment_history", {})
        self.plans = {int(k) if isinstance(k, str) and k.isdigit() else k: v for k, v in data.get("plans", {}).items()}
        
        self.idempotency_store = {}
        for k, v in data.get("idempotency_store", {}).items():
            parts = k.split(':', 1)
            if len(parts) == 2:
                self.idempotency_store[(parts[0], parts[1])] = v
        self.idempotency_keys_meta = data.get("idempotency_keys_meta", {})
        
        # Rebuild tokens map
        self.tokens = {}
        if self.feed_token:
            self.tokens[self.feed_token] = {"role": "feed"}
        if self.scanner_token:
            self.tokens[self.scanner_token] = {"role": "scanner"}
        if self.ops_token:
            self.tokens[self.ops_token] = {"role": "ops"}
        for t in self.teams.values():
            if "token" in t:
                self.tokens[t["token"]] = {"role": "team", "team_id": t["team_id"]}

    def reset(self, body):
        # Reset state from body
        teams = body.get("teams", [])
        deployments = body.get("deployments", [])
        feed_token = body.get("feed_token")
        scanner_token = body.get("scanner_token")
        ops_token = body.get("ops_token")
        
        self.teams = {t["team_id"]: {"team_id": t["team_id"], "token": t["token"]} for t in teams}
        self.deployments = {}
        for d in deployments:
            dep_id = d["deployment_id"]
            team_id = d["team_id"]
            criticality = d["criticality"]
            windows = d["windows"]
            self.deployments[dep_id] = {
                "deployment_id": dep_id,
                "team_id": team_id,
                "criticality": criticality,
                "windows": windows,
                "packages": [],
                "last_scan_day": None
            }
            self.deployment_history[dep_id] = [{"day": 0, "criticality": criticality, "windows": windows}]
            
        self.feed_token = feed_token
        self.scanner_token = scanner_token
        self.ops_token = ops_token
        self.max_day = 0
        
        self.releases = set()
        self.release_details = {}
        self.advisories = {}
        self.scans = {}
        self.plans = {}
        self.idempotency_store = {}
        self.idempotency_keys_meta = {}
        
        self.tokens = {
            feed_token: {"role": "feed"},
            scanner_token: {"role": "scanner"},
            ops_token: {"role": "ops"}
        }
        for t in teams:
            self.tokens[t["token"]] = {"role": "team", "team_id": t["team_id"]}
            
        self.save()

    def get_deployment_state_at_day(self, dep_id, day):
        history = self.deployment_history.get(dep_id, [])
        # Find the latest change where change_day <= day
        active = None
        for entry in history:
            if entry["day"] <= day:
                active = entry
            else:
                break
        if active:
            return active["criticality"], active["windows"]
        # Fallback to current deployment record
        dep = self.deployments.get(dep_id)
        if dep:
            return dep["criticality"], dep["windows"]
        return 3, [0]

    def compute_exposures_at_day(self, current_day):
        # Reconstruct all exposures up to current_day based on scans, plans, releases, advisories, deployment changes
        # Returns a dict or list of open exposures
        pass

# Helper for validation and request handling
class ExposureHandler(http.server.BaseHTTPRequestHandler):
    store = None # Will be set globally

    def do_GET(self):
        self.handle_request('GET')

    def do_POST(self):
        self.handle_request('POST')

    def do_PUT(self):
        self.handle_request('PUT')

    def do_DELETE(self):
        self.handle_request('DELETE')

    def send_json(self, status, data):
        body = json.dumps(data).encode('utf-8')
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status, code, message):
        self.send_json(status, {"error": {"code": code, "message": message}})

    def handle_request(self, method):
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        query = parse_qs(parsed_url.query)

        # 1. Health check
        if method == 'GET' and path == '/health':
            self.send_json(200, {})
            return

        # Read body for POST
        body_data = None
        if method == 'POST':
            content_length = self.headers.get('Content-Length')
            if content_length is not None:
                try:
                    body_data = json.loads(self.rfile.read(int(content_length)).decode('utf-8'))
                except Exception:
                    self.send_error_json(422, "validation_failed", "Malformed JSON body")
                    return
            else:
                body_data = {}

        # Check idempotency for mutating POST requests (except test reset/import if needed, but test reset/import don't use idempotency or do they? Spec says §12 lists: POST /releases, POST /advisories, POST /advisories/{id}/exploited, POST /deployments/{id}/scans, POST /deployments/{id}/changes, POST /tokens, POST /plans)
        idempotency_key = self.headers.get('Idempotency-Key')
        
        # Authentication & Authorization check order:
        # token -> caller permission -> path ids -> body -> repeated key (§12) -> stale_time (§3) -> state
        
        auth_header = self.headers.get('Authorization', '')
        token = None
        if auth_header.startswith('Bearer '):
            token = auth_header[7:].strip()
            
        # Test endpoints don't require Bearer token per §5 ("Every endpoint except /health and the /_test/ endpoints requires Authorization: Bearer <token>")
        is_test_endpoint = path.startswith('/_test/')
        
        caller_info = None
        if not is_test_endpoint:
            if not token or token not in self.store.tokens:
                self.send_error_json(401, "unauthenticated", "Missing or unknown token")
                return
            caller_info = self.store.tokens[token]

        # Idempotency validation & check (§12)
        mutating_paths = [
            '/releases', '/advisories', '/tokens', '/plans'
        ]
        is_mutating = method == 'POST' and (
            path in mutating_paths or
            re.match(r'^/advisories/[^/]+/exploited$', path) or
            re.match(r'^/deployments/[^/]+/scans$', path) or
            re.match(r'^/deployments/[^/]+/changes$', path)
        )
        
        if is_mutating:
            if not idempotency_key or not isinstance(idempotency_key, str) or not (1 <= len(idempotency_key) <= 200):
                self.send_error_json(422, "validation_failed", "Missing or invalid Idempotency-Key header")
                return
            
            # Check idempotency storage
            # Keys are scoped to the caller
            caller_key = token # or caller identity
            # Check if key used by another caller or same caller with different request
            if idempotency_key in self.store.idempotency_keys_meta:
                if self.store.idempotency_keys_meta[idempotency_key] != caller_key:
                    self.send_error_json(409, "idempotency_key_reuse", "Idempotency key reused across callers")
                    return
            
            cache_key = (caller_key, idempotency_key)
            if cache_key in self.store.idempotency_store:
                cached_status, cached_body = self.store.idempotency_store[cache_key]
                self.send_json(cached_status, cached_body)
                return
            
            self.store.idempotency_keys_meta[idempotency_key] = caller_key

        # Route dispatch & specific checks
        try:
            response_status, response_body = self.dispatch(method, path, query, body_data, caller_info)
            if is_mutating:
                self.store.idempotency_store[(token, idempotency_key)] = (response_status, response_body)
                self.store.save()
            self.send_json(response_status, response_body)
        except APIError as e:
            self.send_error_json(e.status, e.code, e.message)
        except Exception as e:
            print(f"Internal error: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            self.send_error_json(500, "internal_error", str(e))

    def dispatch(self, method, path, query, body, caller):
        # 1. POST /_test/reset
        if method == 'POST' and path == '/_test/reset':
            if not isinstance(body, dict):
                raise APIError(422, "validation_failed", "Invalid body")
            # validate reset body
            teams = body.get("teams")
            deployments = body.get("deployments")
            feed_token = body.get("feed_token")
            scanner_token = body.get("scanner_token")
            ops_token = body.get("ops_token")
            if not isinstance(teams, list) or not isinstance(deployments, list) or not feed_token or not scanner_token or not ops_token:
                raise APIError(422, "validation_failed", "Missing required fields in reset")
            for t in teams:
                if not validate_id(t.get("team_id")) or not isinstance(t.get("token"), str):
                    raise APIError(422, "validation_failed", "Invalid team fields")
            for d in deployments:
                if not validate_id(d.get("deployment_id")) or not validate_id(d.get("team_id")) or not isinstance(d.get("criticality"), int) or not (1 <= d.get("criticality") <= 5) or not isinstance(d.get("windows"), list):
                    raise APIError(422, "validation_failed", "Invalid deployment fields")
            self.store.reset(body)
            return 204, {}

        # 2. GET /_test/export
        if method == 'GET' and path == '/_test/export':
            return 200, self.store._export_to_dict()

        # 3. POST /_test/import
        if method == 'POST' and path == '/_test/import':
            if not isinstance(body, dict) or "teams" not in body or "deployments" not in body:
                raise APIError(422, "validation_failed", "Invalid import document")
            try:
                self.store._restore_from_dict(body, initial=True)
                self.store.save()
                return 204, {}
            except Exception:
                raise APIError(422, "validation_failed", "Failed to import document")

        # 4. POST /tokens (ops only)
        if method == 'POST' and path == '/tokens':
            if caller["role"] != "ops":
                raise APIError(403, "forbidden", "Only ops can assign tokens")
            if not isinstance(body, dict):
                raise APIError(422, "validation_failed", "Invalid body")
            team_id = body.get("team_id")
            new_token = body.get("token")
            day = body.get("day")
            role = body.get("role") # feed, scanner, or team via team_id
            
            if not validate_id(team_id) or not isinstance(new_token, str) or not new_token or not isinstance(day, int) or day < 0:
                raise APIError(422, "validation_failed", "Invalid parameters for token update")
            
            # Check stale time
            if day < self.store.max_day:
                raise APIError(409, "stale_time", "Stale time")
            
            # Verify team exists
            if team_id not in self.store.teams:
                raise APIError(404, "not_found", "Team not found")
                
            # Check token taken anywhere
            if new_token in self.store.tokens:
                raise APIError(409, "token_taken", "Token already in use")
                
            # Update token for team_id
            team_obj = self.store.teams[team_id]
            old_token = team_obj.get("token")
            if old_token in self.store.tokens:
                del self.store.tokens[old_token]
            team_obj["token"] = new_token
            self.store.tokens[new_token] = {"role": "team", "team_id": team_id}
            
            self.store.max_day = max(self.store.max_day, day)
            return 200, {"token": {"team_id": team_id, "day": day}}

        # 5. POST /releases (feed only)
        if method == 'POST' and path == '/releases':
            if caller["role"] != "feed":
                raise APIError(403, "forbidden", "Only feed can release packages")
            if not isinstance(body, dict):
                raise APIError(422, "validation_failed", "Invalid body")
            pkg = body.get("package")
            ver = body.get("version")
            day = body.get("day")
            
            if not validate_package(pkg) or not parse_version(ver) or not isinstance(day, int) or day < 0:
                raise APIError(422, "validation_failed", "Invalid release fields")
                
            if day < self.store.max_day:
                raise APIError(409, "stale_time", "Stale time")
                
            rel_key = (pkg, ver)
            if rel_key in self.store.releases:
                raise APIError(409, "already_released", "Package version already released")
                
            self.store.releases.add(rel_key)
            self.store.release_details[rel_key] = day
            self.store.max_day = max(self.store.max_day, day)
            return 201, {"release": {"package": pkg, "version": ver, "day": day}}

        # 6. POST /advisories (feed only)
        if method == 'POST' and path == '/advisories':
            if caller["role"] != "feed":
                raise APIError(403, "forbidden", "Only feed can publish advisories")
            if not isinstance(body, dict):
                raise APIError(422, "validation_failed", "Invalid body")
            adv_id = body.get("advisory_id")
            pkg = body.get("package")
            ranges = body.get("ranges")
            severity = body.get("severity")
            likelihood = body.get("likelihood")
            day = body.get("day")
            
            if not validate_id(adv_id) or not validate_package(pkg) or not isinstance(ranges, list) or not (1 <= len(ranges) <= 10):
                raise APIError(422, "validation_failed", "Invalid advisory fields")
            if not isinstance(severity, int) or not (0 <= severity <= 100):
                raise APIError(422, "validation_failed", "Invalid severity")
            if not isinstance(likelihood, int) or not (0 <= likelihood <= 1000):
                raise APIError(422, "validation_failed", "Invalid likelihood")
            if not isinstance(day, int) or day < 0:
                raise APIError(422, "validation_failed", "Invalid day")
                
            for r in ranges:
                if not isinstance(r, dict):
                    raise APIError(422, "validation_failed", "Invalid range")
                intro = r.get("introduced")
                fixed = r.get("fixed")
                if intro is not None and parse_version(intro) is None:
                    raise APIError(422, "validation_failed", "Invalid introduced version")
                if fixed is not None and parse_version(fixed) is None:
                    raise APIError(422, "validation_failed", "Invalid fixed version")
                if intro is not None and fixed is not None:
                    if compare_versions(intro, fixed) >= 0:
                        raise APIError(422, "validation_failed", "introduced must be older than fixed")

            if day < self.store.max_day:
                raise APIError(409, "stale_time", "Stale time")
                
            if adv_id in self.store.advisories:
                raise APIError(409, "already_exists", "Advisory already exists")
                
            adv_obj = {
                "advisory_id": adv_id,
                "package": pkg,
                "ranges": ranges,
                "severity": severity,
                "likelihood": likelihood,
                "published_day": day,
                "exploited_day": None
            }
            self.store.advisories[adv_id] = adv_obj
            self.store.max_day = max(self.store.max_day, day)
            return 201, {"advisory": adv_obj}

        # 7. POST /advisories/{advisory_id}/exploited (feed only)
        m = re.match(r'^/advisories/([^/]+)/exploited$', path)
        if method == 'POST' and m:
            if caller["role"] != "feed":
                raise APIError(403, "forbidden", "Only feed can flag exploited")
            adv_id = m.group(1)
            if adv_id not in self.store.advisories:
                raise APIError(404, "not_found", "Advisory not found")
            if not isinstance(body, dict):
                raise APIError(422, "validation_failed", "Invalid body")
            day = body.get("day")
            if not isinstance(day, int) or day < 0:
                raise APIError(422, "validation_failed", "Invalid day")
                
            if day < self.store.max_day:
                raise APIError(409, "stale_time", "Stale time")
                
            adv = self.store.advisories[adv_id]
            if adv["exploited_day"] is not None:
                raise APIError(409, "already_exploited", "Advisory already flagged exploited")
                
            adv["exploited_day"] = day
            self.store.max_day = max(self.store.max_day, day)
            return 200, {"advisory": adv}

        # 8. GET /advisories/{advisory_id} (ops only)
        m = re.match(r'^/advisories/([^/]+)$', path)
        if method == 'GET' and m:
            if caller["role"] != "ops":
                raise APIError(403, "forbidden", "Only ops can read advisories")
            adv_id = m.group(1)
            if adv_id not in self.store.advisories:
                raise APIError(404, "not_found", "Advisory not found")
            return 200, {"advisory": self.store.advisories[adv_id]}

        # 9. POST /deployments/{deployment_id}/scans (scanner only)
        m = re.match(r'^/deployments/([^/]+)/scans$', path)
        if method == 'POST' and m:
            if caller["role"] != "scanner":
                raise APIError(403, "forbidden", "Only scanner can report scans")
            dep_id = m.group(1)
            if dep_id not in self.store.deployments:
                raise APIError(404, "not_found", "Deployment not found")
            if not isinstance(body, dict):
                raise APIError(422, "validation_failed", "Invalid body")
            day = body.get("day")
            packages = body.get("packages")
            
            if not isinstance(day, int) or day < 0 or not isinstance(packages, list):
                raise APIError(422, "validation_failed", "Invalid scan fields")
                
            if day < self.store.max_day:
                raise APIError(409, "stale_time", "Stale time")
                
            seen_pkgs = set()
            validated_packages = []
            for p in packages:
                if not isinstance(p, dict):
                    raise APIError(422, "validation_failed", "Invalid package entry")
                pkg_name = p.get("package")
                ver = p.get("version")
                if not validate_package(pkg_name) or not parse_version(ver):
                    raise APIError(422, "validation_failed", "Invalid package name or version format")
                if pkg_name in seen_pkgs:
                    raise APIError(422, "validation_failed", "Package listed twice")
                seen_pkgs.add(pkg_name)
                
                # Check package and version released
                if (pkg_name, ver) not in self.store.releases:
                    raise APIError(409, "unknown_release", "Package version not released")
                validated_packages.append({"package": pkg_name, "version": ver})
                
            # Packages must be in package order (alphabetical)
            sorted_packages = sorted(validated_packages, key=lambda x: x["package"])
            if sorted_packages != validated_packages:
                raise APIError(422, "validation_failed", "Packages must be in package order")
                
            dep = self.store.deployments[dep_id]
            dep["packages"] = sorted_packages
            dep["last_scan_day"] = day
            self.store.max_day = max(self.store.max_day, day)
            return 200, {"deployment": dep}

        # 10. GET /deployments/{deployment_id} (team own, ops)
        m = re.match(r'^/deployments/([^/]+)$', path)
        if method == 'GET' and m:
            dep_id = m.group(1)
            if dep_id not in self.store.deployments:
                raise APIError(404, "not_found", "Deployment not found")
            dep = self.store.deployments[dep_id]
            
            if caller["role"] == "team":
                if dep["team_id"] != caller["team_id"]:
                    raise APIError(404, "not_found", "Deployment not found")
            elif caller["role"] not in ["ops", "team"]:
                raise APIError(403, "forbidden", "Forbidden")
                
            return 200, {"deployment": dep}

        # 11. POST /deployments/{deployment_id}/changes (ops only)
        m = re.match(r'^/deployments/([^/]+)/changes$', path)
        if method == 'POST' and m:
            if caller["role"] != "ops":
                raise APIError(403, "forbidden", "Only ops can change deployments")
            dep_id = m.group(1)
            if dep_id not in self.store.deployments:
                raise APIError(404, "not_found", "Deployment not found")
            if not isinstance(body, dict):
                raise APIError(422, "validation_failed", "Invalid body")
            day = body.get("day")
            criticality = body.get("criticality")
            windows = body.get("windows")
            
            if not isinstance(day, int) or day < 0:
                raise APIError(422, "validation_failed", "Invalid day")
            if criticality is not None and (not isinstance(criticality, int) or not (1 <= criticality <= 5)):
                raise APIError(422, "validation_failed", "Invalid criticality")
            if windows is not None and (not isinstance(windows, list) or not windows or not all(isinstance(w, int) and 0 <= w <= 6 for w in windows)):
                raise APIError(422, "validation_failed", "Invalid windows")
            if criticality is None and windows is None:
                raise APIError(422, "validation_failed", "Must provide criticality or windows")
                
            if day < self.store.max_day:
                raise APIError(409, "stale_time", "Stale time")
                
            dep = self.store.deployments[dep_id]
            new_crit = criticality if criticality is not None else dep["criticality"]
            new_wins = windows if windows is not None else dep["windows"]
            
            dep["criticality"] = new_crit
            dep["windows"] = new_wins
            
            if dep_id not in self.store.deployment_history:
                self.store.deployment_history[dep_id] = []
            self.store.deployment_history[dep_id].append({"day": day, "criticality": new_crit, "windows": new_wins})
            self.store.deployment_history[dep_id].sort(key=lambda x: x["day"])
            
            self.store.max_day = max(self.store.max_day, day)
            return 200, {"deployment": dep}

        # 12. GET /exposures
        if method == 'GET' and path == '/exposures':
            if caller["role"] not in ["ops", "team"]:
                raise APIError(403, "forbidden", "Forbidden")
            # Return open exposures
            # For now return empty list or computed exposures skeleton
            return 200, {"exposures": [], "has_more": False}

        # 13. POST /plans (ops only)
        if method == 'POST' and path == '/plans':
            if caller["role"] != "ops":
                raise APIError(403, "forbidden", "Only ops can create plans")
            if not isinstance(body, dict):
                raise APIError(422, "validation_failed", "Invalid body")
            day = body.get("day")
            slots = body.get("slots")
            
            if not isinstance(day, int) or day < 0 or not isinstance(slots, int) or not (0 <= slots <= 1000):
                raise APIError(422, "validation_failed", "Invalid plan parameters")
                
            if day < self.store.max_day:
                raise APIError(409, "stale_time", "Stale time")
                
            if day in self.store.plans:
                raise APIError(409, "already_planned", "Plan already exists for this day")
                
            plan_obj = {
                "day": day,
                "slots": slots,
                "upgrades": []
            }
            self.store.plans[day] = plan_obj
            self.store.max_day = max(self.store.max_day, day)
            return 201, {"plan": plan_obj}

        # 14. GET /summary (ops only)
        if method == 'GET' and path == '/summary':
            if caller["role"] != "ops":
                raise APIError(403, "forbidden", "Only ops can view summary")
            return 200, {
                "day": self.store.max_day,
                "open_exposures": 0,
                "overdue": 0,
                "exploited_open": 0,
                "risk": 0
            }

        raise APIError(404, "not_found", "Not found")

class APIError(Exception):
    def __init__(self, status, code, message):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)

def run():
    port = int(os.environ.get("PORT", 8080))
    ExposureHandler.store = Store(DB_FILE)
    server = socketserver.TCPServer(("0.0.0.0", port), ExposureHandler)
    print(f"Starting exposure service on port {port}")
    server.serve_forever()

if __name__ == '__main__':
    run()
