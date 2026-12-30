package dev.tracepilot;

import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.tracing.Tracer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

import java.time.Instant;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Collectors;

@SpringBootApplication
@RestController
public class Orders {
    private static final Logger log = LoggerFactory.getLogger(Orders.class);
    private final Tracer tracer;
    private final MeterRegistry meters;
    private final OrderService service = new OrderService();
    private final ConcurrentHashMap<String, Map<String, Object>> samples = new ConcurrentHashMap<>();

    public Orders(Tracer tracer, MeterRegistry meters) {
        this.tracer = tracer;
        this.meters = meters;
    }

    public static void main(String[] args) {
        SpringApplication.run(Orders.class, args);
    }

    @PostMapping("/probe/{scenario}")
    public Map<String, Object> probe(@PathVariable String scenario) {
        String method;
        String input;
        String expected;
        switch (scenario) {
            case "note" -> { method = "label"; input = "null"; expected = ""; }
            case "fee" -> { method = "deliveryFee"; input = "5000"; expected = "0"; }
            case "total" -> { method = "subtotal"; input = "1500000000, 2"; expected = "3000000000"; }
            default -> throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        var parent = tracer.currentSpan();
        var span = tracer.nextSpan().name("OrderService." + method).start();
        String trace = span.context().traceId();
        String actual;
        String stack = "";
        long start = System.nanoTime();
        try (var ignored = tracer.withSpan(span)) {
            actual = switch (scenario) {
                case "note" -> service.label(null);
                case "fee" -> String.valueOf(service.deliveryFee(5000));
                default -> String.valueOf(service.subtotal(1500000000, 2));
            };
        } catch (RuntimeException ex) {
            span.error(ex);
            actual = ex.getClass().getSimpleName();
            stack = Arrays.stream(ex.getStackTrace()).limit(3)
                    .map(StackTraceElement::toString).collect(Collectors.joining("\n"));
        } finally {
            span.end();
        }
        double micros = (System.nanoTime() - start) / 1000.0;
        boolean failed = !expected.equals(actual);
        var counter = meters.counter("lab.probes", "scenario", scenario, "failed", String.valueOf(failed));
        counter.increment();
        String message = "OrderService." + method + "(" + input + ") expected [" + expected
                + "] observed [" + actual + "]";
        log.warn("trace={} {} {}", trace, message, stack);
        if (samples.size() >= 256) samples.keySet().stream().findFirst().ifPresent(samples::remove);
        samples.put(trace, Map.of(
            "logs", Map.of("time", Instant.now().toString(), "message", message, "stack", stack),
            "spans", Map.of("parent", parent == null ? "" : parent.context().spanId(),
                    "child", span.context().spanId(), "method", method, "micros", micros),
            "metrics", Map.of("failed", failed, "count", counter.count(), "scenario", scenario)));
        return Map.of("trace", trace, "failed", failed);
    }

    @GetMapping("/sample/{trace}/{kind}")
    public Object sample(@PathVariable String trace, @PathVariable String kind) {
        var part = samples.getOrDefault(trace, Map.of()).get(kind);
        if (part == null) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        return part;
    }
}
