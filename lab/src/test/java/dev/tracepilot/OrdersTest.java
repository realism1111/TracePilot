package dev.tracepilot;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import static org.junit.jupiter.api.Assertions.*;

@SpringBootTest
class OrdersTest {
    @Autowired Orders orders;

    @Test void probesFailAndCorrelate() {
        for (String name : new String[]{"note", "fee", "total"}) {
            var result = orders.probe(name);
            assertEquals(true, result.get("failed"));
            var trace = result.get("trace").toString();
            assertEquals(32, trace.length());
            for (String kind : new String[]{"logs", "spans", "metrics"}) {
                assertNotNull(orders.sample(trace, kind));
            }
        }
    }
}
