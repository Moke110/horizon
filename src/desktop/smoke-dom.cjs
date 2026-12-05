async function waitFor(find) {
  for (let attempt = 0; attempt < 100; attempt++) {
    const found = find();
    if (found) return found;
    await new Promise(resolve => setTimeout(resolve, 20));
  }
  throw Error('Missing desktop UI: ' + find);
}

function runScenario(contents, scenario, ...args) {
  return contents.executeJavaScript(
    '(' + scenario.toString() + ')((' + waitFor.toString() + '), ...' + JSON.stringify(args) + ')',
  );
}

module.exports = {runScenario};
