package dev.tracepilot;

/** Three independent boundary defects, deliberately retained as lab fixtures. */
public final class OrderService {
    public String label(String note) {
        return note.strip();
    }

    public int deliveryFee(int cents) {
        return cents > 5000 ? 0 : 499;
    }

    public long subtotal(int cents, int quantity) {
        return cents * quantity;
    }
}
