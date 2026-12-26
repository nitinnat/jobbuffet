const { test } = require('node:test')
const assert = require('node:assert')
const { match } = require('./fill')

const text = (text, check = false) => ({ text, check })
const facts = {
  name: text('Sam Example'), first: text('Sam'), last: text('Example'), email: text('sam@example.com'), location: text('New York, NY'), website: text('https://sam.example.com'),
  authorization: text('Yes'), sponsorship: text('Yes, a visa transfer.'), salary: text('$190,000'), relocation: text('No'), notice: text('Two weeks'),
  why_company: text('Because of the search.'), why_role: text('Because of the pipelines.', true), cover_note: text('Dear team.'),
}
const field = (question, more) => ({ id: 1, kind: 'text', question, section: '', hint: '', options: [], most: 0, required: false, state: 'empty', ...more })
const yesNo = { kind: 'choice', options: ['Yes', 'No'] }
const given = (question, more) => match([field(question, more)], facts, 'Acme, Inc.')[0]

test('sponsorship, authorization and salary answer only the question that was saved, and are always checked', () => {
  for (const [question, name] of [
    ['Will you now or in the future require sponsorship?', 'sponsorship'],
    ['Will you now, or in the future, require visa sponsorship to work in the U.S.?', 'sponsorship'],
    ['Do you now or in the future require sponsorship for an employment visa (e.g. H-1B)?', 'sponsorship'],
    ['Are you legally authorized to work in the United States?', 'authorization'],
    ['Work authorization status', 'authorization'],
  ]) {
    const found = given(question, yesNo)
    assert.equal(found?.name, name, question)
    assert.equal(found.check, true, question)
    assert.ok(found.options.includes('yes'), question)
  }
  assert.equal(given('What are your salary expectations for this role?').check, true)
  for (const question of [
    'Do you currently require sponsorship?', 'Can you work without sponsorship now and in the future?', 'Will you now or in the future not require sponsorship?',
    'Will you now or in the future require sponsorship to work in Canada?', 'Will you in the future require sponsorship for a family member?',
    'Are you authorized to work in the United Kingdom?', 'Are you authorized to work for any employer without restriction?', 'What is your current salary?',
    'What was your previous salary and your salary expectation?',
  ]) assert.equal(given(question, yesNo) ?? given(question), undefined, question)
})

test('a personal question or a legal statement stays empty, whatever else it says', () => {
  for (const question of ['Gender', 'What are your pronouns?', 'Race/Ethnicity', 'Are you a veteran?', 'Do you have a disability?', 'How do you identify?', 'Date of birth', 'Are you a US citizen?', 'I agree to the terms', 'I certify that the above is accurate', 'Signature (full name)'])
    for (const more of [{}, yesNo]) assert.equal(given(question, more), undefined, question)
  assert.equal(given('Name', { section: 'Voluntary Self-Identification of Disability' }), undefined)
  assert.equal(given('Name', { hint: 'veteran status' }), undefined)
  assert.equal(given('Are you willing to relocate?', { kind: 'choice', options: ['Yes', 'No', 'Prefer not to say'] }), undefined)
  assert.equal(given('By signing I confirm: full name'), undefined)
})

test('contact fields take the contact line, and near misses do not', () => {
  for (const [question, name] of [['First Name', 'first'], ['Legal last name', 'last'], ['Full name', 'name'], ['E-mail address', 'email'], ['Location (City)', 'location'], ['Portfolio URL', 'website']]) assert.equal(given(question)?.name, name, question)
  for (const question of ['Preferred first name', 'Company name', 'Name of your university', 'Manager’s email', 'Location of your last job', 'Other website', 'Emergency contact phone']) assert.equal(given(question), undefined, question)
})

test('written answers go in text boxes, by what the question asks', () => {
  assert.equal(given('Why do you want to work at Acme, Inc.?', { kind: 'long' }).name, 'why_company')
  assert.deepEqual([given('Why are you interested in this role?', { kind: 'long' })].map(({ name, check }) => [name, check])[0], ['why_role', true])
  for (const question of ['Why are you leaving your current role?', 'Why do you want to leave your company?', 'What do you like to do outside work?', 'Why is there a gap in your work?']) assert.equal(given(question, { kind: 'long' }), undefined, question)
  assert.equal(given('Cover letter', { kind: 'long', most: 5 }), undefined)
})

test('a choice takes a saved Yes or No, never a guess', () => {
  assert.equal(given('Are you willing to relocate?', { kind: 'choice', options: ['Yes, with help', 'No, I am settled'] }), undefined)
  assert.equal(given('Desired salary', { kind: 'number' }).text, '190000')
  assert.equal(match([field('Desired salary', { kind: 'number' })], { salary: text('$180,000 to $200,000') })[0], undefined)
})

test('a saved sentence answers a yes or no question it states the answer to', () => {
  const able = 'Are you legally authorized to work in the United States?'
  const need = 'Will you now or in the future require visa sponsorship?'
  const said = (name, question, answer) => match([field(question, yesNo)], { [name]: text(answer) })[0]
  for (const [answer, wanted] of [
    ['Yes, I am authorized to work in the US', 'yes'],
    ['I am authorized to work in the US; no sponsorship needed.', 'yes'],
    ['I am a US citizen, authorized to work in the US; no sponsorship needed.', 'yes'],
    ['I am authorized to work in the US on F-1 OPT and will need H-1B sponsorship later.', 'yes'],
    ['I’m legally authorised to work in the U.S.', 'yes'],
    ['I am not currently authorized to work in the US.', 'no'],
    ['I will need H-1B sponsorship to work in the US.', undefined],
    ['I am authorized to work in Canada.', undefined],
    ['I am authorized to work only for my current employer.', undefined],
  ]) {
    const found = said('authorization', able, answer)
    assert.equal(found?.options[1], wanted, answer)
    if (wanted) assert.deepEqual([found.check, found.text], [true, answer])
  }
  for (const [answer, wanted] of [
    ['No.', 'no'],
    ['Yes, an H-1B transfer.', 'yes'],
    ['I do not need sponsorship now or in the future.', 'no'],
    ['I will require visa sponsorship.', 'yes'],
    ['I need no sponsorship.', 'no'],
    ['I don’t currently need sponsorship.', undefined],
    ['I do not need sponsorship now but will in the future.', undefined],
    ['Only a TN support letter, no petition.', undefined],
    ['Not while my H-4 EAD is valid.', undefined],
  ]) assert.equal(said('sponsorship', need, answer)?.options[1], wanted, answer)
  // one question's answer never answers another
  assert.equal(said('authorization', need, 'I am authorized to work in the US; no sponsorship needed.'), undefined)
  assert.equal(said('authorization', 'Are you authorized to work in the US for any employer?', 'I am authorized to work in the US on an H-1B.'), undefined)
})

test('a field that holds something is left alone', () => {
  assert.equal(given('Email', { state: 'theirs' }), undefined)
  assert.equal(given('Email', { state: 'ours' }), undefined)
})

test('an employer whose name is a pattern or an ordinary word cannot widen a match', () => {
  assert.equal(match([field('Why do you want to work in Berlin?', { kind: 'long' })], facts, '.*')[0], undefined)
  assert.equal(match([field('Will you now or in the future not require sponsorship?', yesNo)], facts, 'Not')[0], undefined)
})
