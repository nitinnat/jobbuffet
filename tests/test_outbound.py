import unittest
from time import sleep
from unittest import mock

import outbound


class Reply:
    def __init__(self, status, headers=None, chunks=(), pause=0):
        self.status, self.headers, self.chunks, self.pause = status, headers or {}, list(chunks), pause

    def getheader(self, name):
        return self.headers.get(name)

    def getheaders(self):
        return list(self.headers.items())

    def read(self, size):
        sleep(self.pause)
        return self.chunks.pop(0) if self.chunks else b''


class Connection:
    sock = None

    def __init__(self, reply):
        self.reply = reply

    def request(self, method, path, headers):
        self.path = path

    def getresponse(self):
        return self.reply

    def close(self):
        pass


def network(addresses, replies):
    """A resolver from host to addresses and a connector that answers each connection with the next reply, recording the
    addresses it was asked to reach."""
    reached = []

    def connect(parts, port, address, seconds):
        reached.append(address)
        return Connection(replies.pop(0))
    return mock.patch.multiple(outbound, resolve=lambda host, port: addresses[host], connect=connect), reached


class Addresses(unittest.TestCase):
    def test_private_loopback_link_local_and_metadata_addresses_are_not_public(self):
        for address in ('127.0.0.1', '10.1.2.3', '172.16.0.9', '192.168.1.1', '169.254.169.254', '100.64.0.1', '0.0.0.0', '::1',
                        'fe80::1', 'fd00:ec2::254', '::ffff:127.0.0.1', '::ffff:169.254.169.254', '224.0.0.1', '255.255.255.255'):
            self.assertFalse(outbound.public(address), address)
        for address in ('93.184.216.34', '1.1.1.1', '2606:4700:4700::1111'):
            self.assertTrue(outbound.public(address), address)

    def test_only_http_and_https_are_fetched(self):
        for url in ('file:///etc/passwd', 'ftp://example.com/x', 'gopher://example.com', 'javascript:alert(1)', 'http:///nohost'):
            with self.assertRaises(outbound.Blocked):
                outbound.get(url)

    def test_a_name_with_any_private_answer_is_refused_before_connecting(self):
        for answers in (['127.0.0.1'], ['93.184.216.34', '10.0.0.5'], ['169.254.169.254'], ['::1']):
            patch, reached = network({'internal.example': answers}, [Reply(200, chunks=[b'secret'])])
            with patch, self.assertRaises(outbound.Blocked):
                outbound.get('https://internal.example/')
            self.assertEqual(reached, [])


class Redirects(unittest.TestCase):
    def test_every_redirect_is_checked_again(self):
        patch, reached = network({'public.example': ['93.184.216.34'], '169.254.169.254': ['169.254.169.254']},
                                 [Reply(302, {'Location': 'http://169.254.169.254/latest/meta-data/'})])
        with patch, self.assertRaises(outbound.Blocked):
            outbound.get('http://public.example/start')
        self.assertEqual(reached, ['93.184.216.34'])

    def test_a_redirect_to_another_scheme_is_refused(self):
        patch, _ = network({'public.example': ['93.184.216.34']}, [Reply(301, {'Location': 'file:///etc/passwd'})])
        with patch, self.assertRaises(outbound.Blocked):
            outbound.get('http://public.example/')

    def test_a_relative_redirect_is_followed_on_the_same_checked_host(self):
        patch, reached = network({'public.example': ['93.184.216.34']},
                                 [Reply(301, {'Location': '/next'}), Reply(200, {'Content-Type': 'text/plain'}, [b'ok'])])
        with patch:
            found = outbound.get('http://public.example/')
        self.assertEqual((found.status, found.url, found.body, reached), (200, 'http://public.example/next', b'ok', ['93.184.216.34'] * 2))

    def test_a_redirect_loop_stops(self):
        patch, _ = network({'public.example': ['93.184.216.34']}, [Reply(302, {'Location': '/again'}) for _ in range(10)])
        with patch, self.assertRaises(outbound.Blocked):
            outbound.get('http://public.example/')


class Limits(unittest.TestCase):
    def test_a_declared_or_streamed_body_over_the_cap_is_refused(self):
        for reply in (Reply(200, {'Content-Length': '999999'}, [b'x']), Reply(200, chunks=[b'x' * 600, b'x' * 600])):
            patch, _ = network({'public.example': ['93.184.216.34']}, [reply])
            with patch, self.assertRaises(outbound.TooLarge):
                outbound.get('http://public.example/', limit=1000)

    def test_a_slow_body_runs_out_of_time(self):
        patch, _ = network({'public.example': ['93.184.216.34']}, [Reply(200, chunks=[b'x'] * 20, pause=0.02)])
        with patch, self.assertRaises(TimeoutError):
            outbound.get('http://public.example/', seconds=0.05)


if __name__ == '__main__':
    unittest.main()
