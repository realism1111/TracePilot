package dev.tracepilot;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class OrderContract {
    final OrderService service = new OrderService();

    @Test void note() { assertEquals("", service.label(null)); }
    @Test void fee() { assertEquals(0, service.deliveryFee(5000)); }
    @Test void total() { assertEquals(3000000000L, service.subtotal(1500000000, 2)); }

    @Test void regression() {
        assertEquals("fragile", service.label("  fragile "));
        assertEquals("", service.label(" "));
        assertEquals(499, service.deliveryFee(4999));
        assertEquals(0, service.deliveryFee(5001));
        assertEquals(2500L, service.subtotal(1250, 2));
        assertEquals(0L, service.subtotal(333, 0));
    }
}
