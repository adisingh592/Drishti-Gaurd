package com.drishtiguard.events.api;

import com.drishtiguard.events.api.dto.CameraDto;
import com.drishtiguard.events.service.CameraService;
import io.swagger.v3.oas.annotations.Operation;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/cameras")
public class CameraController {

    private final CameraService cameraService;

    public CameraController(CameraService cameraService) {
        this.cameraService = cameraService;
    }

    @GetMapping
    @Operation(summary = "List every camera seen so far, with its last-seen timestamp")
    public List<CameraDto> listCameras() {
        return cameraService.listCameras();
    }
}
