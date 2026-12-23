import unittest

import claims

SOURCE = ['Initech, Senior Software Engineer · Jan 2020 – Present',
          'Owned RAG from ingestion to answers: hybrid search over 40,000 documents with a reranker']


class Unsupported(unittest.TestCase):
    def check(self, text):
        return claims.unsupported(text, SOURCE)

    def test_what_the_sources_contain_passes(self):
        for text in ['I built hybrid search over 40000 documents at Initech in 2020 [about X%].',
                     'Owned RAG from ingestion to answers. The reranker sat after hybrid search.', 'Initech’s search used a reranker.',
                     'When search missed, I owned the fix; we shipped it.', '- I owned RAG at Initech.',
                     'Situation: search missed part codes. Task: I owned RAG. Action: I added a reranker. Result: [what changed].']:
            self.assertEqual(self.check(text), [], text)

    def test_names_are_caught_at_every_position(self):
        for text in ['Globex hired me to fix search.', 'Situation: Globex needed search.', 'I owned it; Hooli adopted it.',
                     'I owned it. Globex adopted it.', '"Globex" was the customer.', 'Globex’s search missed part codes.',
                     "Globex's search missed part codes.", '- Globex was the customer.', '“Globex” was the customer.',
                     'I moved to Globex in March.']:
            self.assertTrue({'Globex', 'Hooli'} & set(self.check(text)), text)

    def test_look_alike_characters_are_normalised_or_caught(self):
        self.assertEqual(self.check('I worked at Ⅿicrosoft.'), ['Microsoft'])
        self.assertEqual(self.check('I worked at Мicrosoft.'), ['Мicrosoft'])
        self.assertEqual(self.check('I built ＲＡＧ at Initech.'), [])

    def test_numbers_titles_dates_and_technologies(self):
        self.assertEqual(self.check('I cut costs by 73% with 40,001 rows as a Staff Engineer in March, using Kubernetes.'),
                         ['73%', '40,001', 'Staff Engineer', 'Kubernetes', 'March'])
        self.assertEqual(self.check('I tuned the reranker with kafka.'), ['Kafka'])

    def test_spelled_out_quantities(self):
        for text, term in [('Two engineers joined.', 'two'), ('Thirteen engineers joined.', 'thirteen'),
                           ('Fourteen engineers joined.', 'fourteen'), ('Nineteen engineers joined.', 'nineteen'),
                           ('Twenty engineers joined.', 'twenty'), ('Forty engineers joined.', 'forty'),
                           ('I served hundreds of teams.', 'hundreds'), ('I served thousands of teams.', 'thousands'),
                           ('Search reached millions of users.', 'millions'), ('Latency fell threefold.', 'threefold'),
                           ('Recall rose twofold.', 'twofold'), ('Recall rose ten-fold.', 'ten-fold'),
                           ('We cut it by a third.', 'a third'), ('A quarter of queries failed.', 'a quarter'),
                           ('Half the queries failed.', 'half'), ('Latency halved.', 'halved'), ('Recall doubled.', 'doubled'),
                           ('I ran a dozen reviews.', 'dozen')]:
            self.assertIn(term, self.check(text), text)
        self.assertEqual(claims.unsupported('Recall doubled.', ['Recall doubled after the change']), [])
