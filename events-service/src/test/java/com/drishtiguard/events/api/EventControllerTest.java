package com.drishtiguard.events.api;

import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.drishtiguard.events.api.dto.EventListResponse;
import com.drishtiguard.events.service.EventService;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.test.web.servlet.MockMvc;

/**
 * Checks the error-response contract (consistent ApiError JSON for both bad
 * input and a missing resource) and that a valid request reaches the service
 * layer with its parameters parsed correctly. EventService is mocked — the
 * database/Redis behaviour has its own tests.
 */
@WebMvcTest(EventController.class)
class EventControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private EventService eventService;

    @Test
    void listEvents_defaultsLimitTo20_andReturnsServiceResult() throws Exception {
        when(eventService.listEvents(isNull(), isNull(), isNull(), isNull(), isNull(), eq(20)))
                .thenReturn(new EventListResponse(List.of(), null));

        mockMvc.perform(get("/api/events"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items").isArray())
                .andExpect(jsonPath("$.items").isEmpty());
    }

    @Test
    void listEvents_limitAboveMax_returns400WithApiErrorShape() throws Exception {
        mockMvc.perform(get("/api/events").param("limit", "500"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.status").value(400))
                .andExpect(jsonPath("$.error").value("Bad Request"))
                .andExpect(jsonPath("$.fieldErrors").isArray());
    }

    @Test
    void listEvents_limitBelowMin_returns400() throws Exception {
        mockMvc.perform(get("/api/events").param("limit", "0"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.status").value(400));
    }

    @Test
    void getEvent_unknownId_returns404WithApiErrorShape() throws Exception {
        UUID id = UUID.randomUUID();
        when(eventService.getEvent(id)).thenReturn(Optional.empty());

        mockMvc.perform(get("/api/events/{id}", id))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.status").value(404))
                .andExpect(jsonPath("$.error").value("Not Found"))
                .andExpect(jsonPath("$.message").value("Event not found: " + id));
    }

    @Test
    void getEvent_malformedId_returns400() throws Exception {
        mockMvc.perform(get("/api/events/{id}", "not-a-uuid"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.status").value(400));
    }
}
