const sizeLabels = ["size: XS", "size: S", "size: M", "size: L", "size: XL"];

export async function applySizeLabel({
  github,
  core,
  owner,
  repo,
  issueNumber,
  files,
  labelNames,
}) {
  const excludedLockfiles = new Set(["pnpm-lock.yaml", "yarn.lock", "bun.lockb"]);
  const totalChangedLines = files.reduce((total, file) => {
    const path = file.filename ?? "";
    return path.startsWith("docs/") || excludedLockfiles.has(path)
      ? total
      : total + (file.additions ?? 0) + (file.deletions ?? 0);
  }, 0);
  let targetSizeLabel = "size: XL";
  if (totalChangedLines < 50) {
    targetSizeLabel = "size: XS";
  } else if (totalChangedLines < 200) {
    targetSizeLabel = "size: S";
  } else if (totalChangedLines < 500) {
    targetSizeLabel = "size: M";
  } else if (totalChangedLines < 1000) {
    targetSizeLabel = "size: L";
  }

  try {
    await github.rest.issues.getLabel({ owner, repo, name: targetSizeLabel });
  } catch (error) {
    if (error?.status !== 404) throw error;
    core.info(
      `Skipping ${targetSizeLabel} on #${issueNumber} because the repository label does not exist yet.`,
    );
    return;
  }

  // Remove a stale size first so a full label list can take the correct one.
  for (const name of labelNames) {
    if (sizeLabels.includes(name) && name !== targetSizeLabel) {
      await github.rest.issues.removeLabel({ owner, repo, issue_number: issueNumber, name });
      labelNames.delete(name);
    }
  }
  if (!labelNames.has(targetSizeLabel)) {
    const added = await addLabelsWithinCap({
      github,
      core,
      owner,
      repo,
      issueNumber,
      labels: [targetSizeLabel],
    });
    if (added) labelNames.add(targetSizeLabel);
  }
}

// Label steps are informational. A full 100-label list warns and continues.
// Every other API error still fails the step.
export function nextBackfillPage({ page, perPage, processed, maxCount, processAll, lastPageCount }) {
  if (lastPageCount === 0 || (lastPageCount != null && lastPageCount < perPage)) return null;
  if (!processAll && processed >= maxCount) return null;
  return { page, perPage };
}

export async function addLabelsWithinCap({ github, core, owner, repo, issueNumber, labels }) {
  const present = [];
  for (const name of labels) {
    try {
      await github.rest.issues.getLabel({ owner, repo, name });
      present.push(name);
    } catch (error) {
      if (error?.status !== 404) throw error;
      core.info(
        `Skipping label ${JSON.stringify(name)} on #${issueNumber} because the repository label does not exist yet.`,
      );
    }
  }
  if (present.length === 0) return false;
  try {
    await github.rest.issues.addLabels({ owner, repo, issue_number: issueNumber, labels: present });
    return true;
  } catch (error) {
    if (error?.status !== 422 || !/cannot have more than 100 labels/i.test(error.message ?? "")) {
      throw error;
    }
    core.warning(
      `Skipping label ${labels.map((label) => JSON.stringify(label)).join(", ")} on #${issueNumber}: GitHub caps issues at 100 labels.`,
    );
    return false;
  }
}
