# Resolve the protected box from the independent monitoring playbook.
$play = Get-Content -Raw -LiteralPath "$PSScriptRoot/../../ansible/playbooks/rehearsal-monitoring.yml"
$boxes = [regex]::Matches($play, '(?m)^ +customer: +(b[0-9a-hjkmnp-tv-z]{5}) *\r?$')
if ($boxes.Count -ne 1) { throw 'Expected one rehearsal box.' }
$boxes[0].Groups[1].Value
