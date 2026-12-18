import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'edx-course-watch.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.type === 'n8n-nodes-base.code');
assert.ok(node, 'workflow must contain the Code node');
assert.equal(node.name, 'Filter new courses and build digest');
const code = node.parameters.jsCode;

const realRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);

const settings = {
  searchUrls: 'https://www.edx.org/search?q=python',
  maxResults: 10,
  keywords: '',
  excludeKeywords: '',
  providerFilter: '',
  levelFilter: '',
  onlyNew: true,
  stateDays: 30,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

// First run: all five live rows are new, sorted by title, card metadata parsed.
const state1 = {};
const first = runCode(realRows, state1);
assert.equal(first.length, 1, 'first run returns one digest item');
assert.equal(first[0].json.count, 5);
assert.equal(first[0].json.subject, 'edX course watch: 5 new courses');
assert.equal(first[0].json.courses.length, 5);
const titles = first[0].json.courses.map((course) => course.title);
assert.deepEqual(titles, [
  'Computing in Python I: Fundamentals and Procedural Programming',
  "CS50's Introduction to Programming with Python",
  'Programming for Everybody (Getting Started with Python)',
  'Python Basics for Data Science',
  'Using Python for Research',
]);
const cs50 = first[0].json.courses[1];
assert.equal(cs50.provider, 'Harvard University');
assert.equal(cs50.company, 'Harvard University');
assert.equal(cs50.level, 'Introductory');
assert.equal(cs50.duration_text, '3 months to complete');
assert.equal(cs50.query, 'python');
assert.equal(cs50.topic, 'python');
assert.equal(cs50.source, 'edx-courses-scraper');
assert.equal(cs50.kind, 'courses');
assert.equal(cs50.url, "https://www.edx.org/learn/python/harvard-university-cs50-s-introduction-to-programming-with-python");
assert.ok(cs50.scraped_at);
assert.ok(first[0].json.digest.includes('edX courses: 5 new courses'));
assert.ok(first[0].json.digest.includes('https://apify.com/benthepythondev/edx-courses-scraper'));
assert.equal(first[0].json.digest.endsWith('Powered by https://apify.com/benthepythondev/edx-courses-scraper'), true);
assert.equal(first[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.equal(Object.keys(state1.edxCoursesSeen).length, 5);

// Second run with the same rows: no new courses, nothing sent.
const second = runCode(realRows, state1);
assert.deepEqual(second, [], 'second run returns no items');
assert.equal(Object.keys(state1.edxCoursesSeen).length, 5);

// Third run: one new course, one no_results marker and one seen row; only the new course is returned.
const newRow = {
  source: 'edx-courses-scraper',
  kind: 'courses',
  index: 1,
  title: 'Introduction to Data Science with Python',
  company: 'Harvard University',
  url: 'https://www.edx.org/learn/data-science/harvard-university-introduction-to-data-science-with-python?queryID=abc',
  description: 'Course | Introduction to Data Science with Python | Harvard University | 8 weeks to complete | Advanced level',
  input_url: 'https://www.edx.org/search?q=data+science',
  source_url: 'https://www.edx.org/search?q=data+science&tab=course',
};
const third = runCode([{ status: 'no_results' }, realRows[0], newRow], state1);
assert.equal(third.length, 1);
assert.equal(third[0].json.count, 1);
assert.equal(third[0].json.courses[0].title, 'Introduction to Data Science with Python');
assert.equal(third[0].json.courses[0].level, 'Advanced');
assert.equal(third[0].json.courses[0].duration_text, '8 weeks to complete');
assert.equal(third[0].json.courses[0].query, 'data science');
assert.ok(state1.edxCoursesSeen['https://www.edx.org/learn/data-science/harvard-university-introduction-to-data-science-with-python'] > 0);

// Local filters: keyword, exclude, provider and level are case-insensitive.
const filtered = runCode(realRows, {}, {
  ...settings,
  keywords: 'python',
  excludeKeywords: 'for everybody',
  providerFilter: 'harvard',
  levelFilter: 'introductory',
});
assert.equal(filtered.length, 1);
assert.deepEqual(
  filtered[0].json.courses.map((course) => course.title),
  ["CS50's Introduction to Programming with Python"],
);

// Non-edX URLs, course detail URLs and entries without titles are dropped.
const junk = [
  { title: 'Bad host', url: 'https://www.coursera.org/learn/python', description: '' },
  { title: 'Topic hub', url: 'https://www.edx.org/learn/python', description: '' },
  { title: '', url: 'https://www.edx.org/learn/python/harvard-university-empty', description: '' },
  { title: '  ', url: 'https://www.edx.org/learn/python/harvard-university-blank', description: '' },
];
assert.deepEqual(runCode(junk, {}), []);

// Empty input and only a no_results marker produce no items.
assert.deepEqual(runCode([], {}), []);
assert.deepEqual(runCode([{ status: 'no_results', message: 'none' }], {}), []);

// onlyNew false reports every matching course again without adding duplicate rows.
const repeatState = { edxCoursesSeen: { [cs50.url]: Date.now() } };
const repeated = runCode(realRows, repeatState, { ...settings, onlyNew: false });
assert.equal(repeated.length, 1);
assert.equal(repeated[0].json.count, 5);
assert.equal(repeated[0].json.courses.length, 5);

// State entries older than stateDays are pruned, recent ones stay.
const pruneState = {
  edxCoursesSeen: {
    [cs50.url]: Date.now() - 2 * 86400000,
    'https://www.edx.org/learn/old/old-course': Date.now() - 31 * 86400000,
  },
};
const pruned = runCode([realRows[0], realRows[1]], pruneState, { ...settings, stateDays: 30 });
assert.equal(pruned[0].json.courses.length, 1);
assert.equal(pruned[0].json.courses[0].title, 'Python Basics for Data Science');
assert.ok(pruneState.edxCoursesSeen[cs50.url], 'recent seen key kept');
assert.equal('https://www.edx.org/learn/old/old-course' in pruneState.edxCoursesSeen, false, 'stale seen key pruned');

console.log('all checks passed');
