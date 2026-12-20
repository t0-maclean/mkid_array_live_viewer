import unittest
import asyncio
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from server import ViewState, application


def catalog():
    return [SimpleNamespace(channel=c, bias=SimpleNamespace(df_calibration=1e6))
            for c in (1, 2)]


class FrameDeliveryTests(unittest.TestCase):
    def test_publish_requires_all_channels_and_retains_partial_bin(self):
        state = ViewState()
        state.begin(catalog(), 10)
        for b in state.consumer.bins.values():
            b.baseline_samples = 1
            b.bin_samples = 3
        state.consumer.feed_block(1, [1, 2, 3], [0]*3, [0, .1, .2])
        state.consumer.flush()
        state.publish()
        self.assertFalse(state.frames)
        state.consumer.feed_block(2, [1, 2, 3], [0]*3, [0, .1, .2])
        state.consumer.flush()
        state.publish()
        self.assertEqual(len(state.frames), 1)
        self.assertEqual(state.frames[0]["count"], 2)
        state.publish()
        self.assertEqual(len(state.frames), 1)

    def test_unequal_tails_are_never_joined(self):
        state = ViewState()
        state.begin(catalog(), 10)
        for b in state.consumer.bins.values():
            b.baseline_samples = 1
        state.consumer.feed_block(1, [1, 2, 3], [0]*3, [0, .1, .2])
        state.consumer.feed_block(2, [1, 2], [0]*2, [0, .1])
        state.consumer.flush()
        state.publish()
        self.assertFalse(state.frames)

    def test_new_segment_keeps_history_and_cursor_filters_delivery(self):
        state = ViewState()
        for _ in range(2):
            state.begin(catalog(), 1)
            for b in state.consumer.bins.values():
                b.baseline_samples = 1
                b.bin_samples = 1
            for channel in (1, 2):
                state.consumer.feed_block(channel, [1, 2], [0, 0], [0, 1])
            state.publish()
        self.assertEqual([f["segment"] for f in state.frames], [1, 2])
        self.assertEqual([f["id"] for f in state.snapshot(after=1)["frames"]], [2])
        self.assertEqual(state.consumer.bins[1].baseline_count, 1)

    def test_global_history_remains_bounded_across_segments(self):
        state = ViewState()
        for n in range(700):
            state.frames.append({"id": n})
        self.assertEqual(len(state.snapshot()["frames"]), 600)
        self.assertEqual(state.snapshot()["frames"][0]["id"], 100)


class MockStopTests(unittest.IsolatedAsyncioTestCase):
    async def call_stop(self, state):
        app = application(state)
        route = next(r for r in app.router.routes()
                     if r.method == "POST" and r.resource.canonical == "/api/stop-mock")
        request = make_mocked_request("POST", "/api/stop-mock",
                                      headers={"Content-Type": "application/json"})
        return await route.handler(request)

    async def test_stop_waits_for_owned_mock_and_keeps_web_history(self):
        state = ViewState()
        state.owns_mock = True
        state.frames.append({"id": 1})

        async def acquisition():
            await state.mock_stop.wait()
            state.owns_mock = False
            state.status = "Stopped"

        state.acquisition_task = asyncio.create_task(acquisition())
        response = await self.call_stop(state)
        self.assertEqual(response.status, 200)
        self.assertFalse(state.stop.is_set())
        self.assertTrue(state.acquisition_task.done())
        self.assertEqual(state.snapshot()["frames"], [{"id": 1}])
        self.assertFalse(state.snapshot()["can_stop_mock"])

    async def test_stop_rejects_source_not_owned_as_mock(self):
        state = ViewState()
        with self.assertRaises(web.HTTPConflict):
            await self.call_stop(state)
        self.assertFalse(state.mock_stop.is_set())


if __name__ == "__main__":
    unittest.main()
